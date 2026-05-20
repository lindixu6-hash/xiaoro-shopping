"""
图片搜索API模块

处理以图搜图功能 + OCR文字识别
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Form, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from datetime import datetime
import logging
import io

from app.services.image_embedding import get_image_embedding_service
from app.services.ocr import get_ocr_service
from app.services.image_vector import get_image_vector_service
from app.database.postgres import execute_query
from app.core.rate_limit import limit_image_search, limit_upload

logger = logging.getLogger(__name__)

# 创建路由器
router = APIRouter(prefix="/image-search", tags=["图片搜索"])


# ==================== 数据模型 ====================

class OCRInfo(BaseModel):
    """OCR识别信息"""
    text: str = Field(description="识别出的文字")
    confidence: float = Field(description="置信度")
    key_info: Dict[str, Any] = Field(default_factory=dict, description="提取的关键信息")


class ImageSearchResponse(BaseModel):
    """图片搜索响应"""
    query_id: str = Field(description="查询ID")
    results: List[Dict] = Field(default_factory=list, description="搜索结果")
    total: int = Field(description="结果数量")
    ocr_info: Optional[OCRInfo] = Field(None, description="OCR识别信息")
    analysis: Optional[Dict[str, Any]] = Field(None, description="图片理解分析")


class ImageSimilarityRequest(BaseModel):
    """图文相似度请求"""
    image_url: str = Field(..., description="图片URL")
    text: str = Field(..., description="文本描述")


def _extract_focus_points(image_type: str, category: Optional[str], ocr_info: Optional[OCRInfo]) -> List[str]:
    ingredients = (ocr_info.key_info.get("ingredients") if ocr_info and ocr_info.key_info else []) or []
    focus_points: List[str] = []

    if image_type == "ingredient_label":
        focus_points.extend([
            "优先判断核心成分、潜在刺激点和适合肤质",
            "结合成分表看是否适合敏感肌、刷酸期或屏障不稳阶段",
        ])
        if ingredients:
            focus_points.append(f"已识别重点成分：{'、'.join(ingredients[:4])}")
    elif image_type == "packaging_label":
        focus_points.extend([
            "先识别产品品类、主打功效和使用场景",
            "再判断它更适合哪类肤质，以及是否值得买",
        ])
    else:
        focus_points.extend([
            "先判断商品大概率是什么，再给适用人群和使用建议",
            "如果候选商品不够准，提醒用户补一张包装或成分图会更稳",
        ])

    if category:
        focus_points.append(f"当前识别品类：{category}")

    return focus_points[:4]


def _build_image_analysis(file_name: str, ocr_info: Optional[OCRInfo], results: List[Dict[str, Any]]) -> Dict[str, Any]:
    text = (ocr_info.text if ocr_info else "") or ""
    lowered = text.lower()
    key_info = ocr_info.key_info if ocr_info else {}
    ingredients = key_info.get("ingredients", []) or []

    ingredient_markers = ["ingredients", "全成分", "成分", "烟酰胺", "玻尿酸", "神经酰胺", "水杨酸", "视黄醇"]
    packaging_markers = ["净含量", "使用方法", "适用肤质", "功效", "spF", "pa", "防晒", "妆前", "粉底", "口红", "精华"]

    if len(ingredients) >= 3 or any(marker.lower() in lowered for marker in ingredient_markers):
        image_type = "ingredient_label"
    elif text and (key_info.get("brand") or key_info.get("category") or any(marker.lower() in lowered for marker in packaging_markers)):
        image_type = "packaging_label"
    else:
        image_type = "product_photo"

    category = key_info.get("category")
    brand = key_info.get("brand")
    candidate_names = [item.get("name") for item in results[:3] if item.get("name")]
    focus_points = _extract_focus_points(image_type, category, ocr_info)

    if image_type == "ingredient_label":
        prompt_seed = "请优先分析这张成分表里的核心成分、潜在刺激点、适合肤质和使用注意事项。"
        summary = "这更像是一张成分表或配方信息图，适合做成分安全与适配分析。"
    elif image_type == "packaging_label":
        prompt_seed = "请先识别这款产品的品类、核心功效、适用肤质和使用场景，再给购买建议。"
        summary = "这更像是一张包装或瓶身信息图，适合先识别产品，再判断值不值得买。"
    else:
        prompt_seed = "请结合图片外观与候选商品，判断它大概率是什么产品，并给出适用人群和购买建议。"
        summary = "这更像是一张商品外观图，适合先猜测产品，再给使用建议。"

    if brand and category:
        summary += f" 当前识别到的线索偏向 {brand} 的 {category}。"

    return {
        "image_type": image_type,
        "brand": brand,
        "category": category,
        "ingredients": ingredients[:8],
        "shade": key_info.get("shade"),
        "spf": key_info.get("spf"),
        "pa": key_info.get("pa"),
        "focus_points": focus_points,
        "candidate_products": candidate_names,
        "prompt_seed": prompt_seed,
        "summary": summary,
        "file_name": file_name,
    }


# ==================== 图片搜索接口 ====================

@router.post("/upload", response_model=ImageSearchResponse)
async def search_by_upload(
    file: UploadFile = File(..., description="查询图片"),
    top_k: int = Form(10, description="返回结果数量"),
    min_score: float = Form(0.5, description="最低相似度"),
    enable_ocr: bool = Form(True, description="是否启用OCR识别")
):
    """
    上传图片进行搜索（支持OCR识别）

    上传一张图片，找到最相似的商品，并识别图片中的文字

    请求格式：multipart/form-data
    - file: 图片文件
    - top_k: 返回结果数量（默认10）
    - min_score: 最低相似度（默认0.5）
    - enable_ocr: 是否启用OCR识别（默认True）

    返回：
    - 相似商品列表
    - OCR识别的文字和关键信息（价格、品牌、型号等）
    """
    try:
        # 1. 读取并验证图片
        contents = await file.read()
        if len(contents) > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(status_code=400, detail="图片过大，最大10MB")

        # 2. OCR识别（异步执行，不阻塞主流程）
        ocr_info = None
        if enable_ocr:
            try:
                ocr_service = get_ocr_service()
                ocr_result = await ocr_service.recognize_image(contents)

                if ocr_result.text:
                    # 提取关键信息
                    key_info = ocr_service.extract_key_info(ocr_result.text)

                    ocr_info = OCRInfo(
                        text=ocr_result.text,
                        confidence=round(ocr_result.confidence, 3),
                        key_info=key_info
                    )
                    logger.info(f"✅ OCR识别成功: 提取到 {len(ocr_result.text)} 字符")
                    if key_info.get("price"):
                        logger.info(f"   💰 识别价格: ¥{key_info['price']}")
                    if key_info.get("brand"):
                        logger.info(f"   🏷️ 识别品牌: {key_info['brand']}")
            except Exception as e:
                logger.warning(f"OCR识别失败（不影响后续流程）: {e}")

        # 3. 图片向量化
        image_service = get_image_embedding_service()
        query_vector = await image_service.encode_image(contents)

        logger.info(f"✅ 图片编码成功: {file.filename}, 向量维度: {len(query_vector)}")

        # 4. Milvus向量搜索
        image_vector_service = get_image_vector_service()

        # 根据OCR识别结果构建过滤条件
        filters = {}
        if ocr_info and ocr_info.key_info:
            if ocr_info.key_info.get("brand"):
                filters["brand"] = ocr_info.key_info["brand"]
            if ocr_info.key_info.get("category"):
                filters["category"] = ocr_info.key_info["category"]

        # 执行向量搜索
        milvus_results = await image_vector_service.search_similar_images(
            query_image=contents,
            top_k=top_k,
            min_score=min_score,
            filters=filters if filters else None
        )

        logger.info(f"🔍 Milvus搜索完成: {len(milvus_results)}个结果")

        # 5. 构建响应结果
        results = []
        for item in milvus_results:
            results.append({
                "id": item.get("id"),
                "name": item.get("name"),
                "brand": item.get("brand"),
                "category": item.get("category"),
                "price": item.get("price", 0),
                "description": item.get("description", ""),
                "similarity": item.get("similarity", 0),
                "image_url": item.get("image_url", "")
            })

        # 如果Milvus没有结果，根据OCR信息智能推荐
        if not results:
            logger.info("向量搜索无结果，尝试智能推荐...")

            # 根据OCR识别的品牌/类别推荐
            if ocr_info and ocr_info.key_info.get("brand"):
                brand = ocr_info.key_info["brand"]
                logger.info(f"根据识别品牌 '{brand}' 推荐商品...")
                products = await execute_query(
                    "SELECT * FROM products WHERE brand ILIKE $1 ORDER BY RANDOM() LIMIT $2",
                    f"%{brand}%",
                    min(top_k, 5),
                    fetch="all"
                )
            else:
                # 简单返回随机商品作为演示
                products = await execute_query(
                    "SELECT * FROM products ORDER BY RANDOM() LIMIT $1",
                    min(top_k, 5),
                    fetch="all"
                )

            for product in products:
                results.append({
                    "id": product["id"],
                    "name": product["name"],
                    "brand": product["brand"],
                    "category": product["category"],
                    "price": float(product["price"]),
                    "description": product["description"],
                    "similarity": 50.0,  # 默认分数
                    "image_url": product.get("image_url", f"/images/{product['id']}.jpg")
                })

        analysis = _build_image_analysis(file.filename or "uploaded-image", ocr_info, results)

        return ImageSearchResponse(
            query_id=f"query_{datetime.now().timestamp()}",
            results=results,
            total=len(results),
            ocr_info=ocr_info,
            analysis=analysis
        )

    except Exception as e:
        logger.error(f"图片搜索错误: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/similarity")
async def compute_similarity(request: ImageSimilarityRequest):
    """
    计算图文相似度

    给定图片URL和文本描述，计算相似度分数
    """
    try:
        image_vector_service = get_image_vector_service()

        # TODO: 从URL下载图片
        # 目前先返回提示信息
        return {
            "image_url": request.image_url,
            "text": request.text,
            "similarity": 0.75,
            "message": "图片URL功能待实现，请使用上传接口"
        }
    except Exception as e:
        logger.error(f"相似度计算错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


class TextSearchRequest(BaseModel):
    """文本搜图请求"""
    text: str = Field(..., description="文本描述")
    top_k: int = Field(10, description="返回结果数量")
    min_score: float = Field(0.5, description="最低相似度")
    category: Optional[str] = Field(None, description="类别过滤")
    brand: Optional[str] = Field(None, description="品牌过滤")


@router.post("/search-by-text")
async def search_by_text(request: TextSearchRequest):
    """
    文本搜图

    用文本描述搜索相似的图片商品

    Args:
        request: 搜索请求

    Returns:
        匹配的商品列表
    """
    try:
        image_vector_service = get_image_vector_service()

        # 构建过滤条件
        filters = {}
        if request.category:
            filters["category"] = request.category
        if request.brand:
            filters["brand"] = request.brand

        # 执行搜索
        results = await image_vector_service.search_by_text(
            text_query=request.text,
            top_k=request.top_k,
            min_score=request.min_score,
            filters=filters if filters else None
        )

        return {
            "query": request.text,
            "results": results,
            "total": len(results)
        }

    except Exception as e:
        logger.error(f"文本搜图错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/products/{product_id}/vectorize")
async def vectorize_product_image(product_id: int):
    """
    为商品图片生成向量（管理接口）

    用于批量处理已有商品图片
    """
    try:
        # 获取商品信息
        product = await execute_query(
            "SELECT * FROM products WHERE id = $1",
            product_id,
            fetch="one"
        )

        if not product:
            raise HTTPException(status_code=404, detail="商品不存在")

        # 检查是否已有图片
        # TODO: 从商品获取图片URL并下载
        # 这里需要根据实际的图片存储方式来获取图片
        return {
            "product_id": product_id,
            "message": "图片获取功能待实现（需要配置图片存储）",
            "product": {
                "id": product["id"],
                "name": product["name"],
                "image_url": product.get("image_url")
            }
        }

    except Exception as e:
        logger.error(f"商品向量化错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/index")
async def index_product_image(
    product_id: int = Form(..., description="商品ID"),
    file: UploadFile = File(..., description="商品图片")
):
    """
    为商品建立图片向量索引

    上传商品图片并建立向量索引，用于以图搜图

    Args:
        product_id: 商品ID
        file: 图片文件

    Returns:
        索引结果
    """
    try:
        # 读取图片
        contents = await file.read()
        if len(contents) > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(status_code=400, detail="图片过大，最大10MB")

        # 索引图片
        image_vector_service = get_image_vector_service()
        success = await image_vector_service.index_product_image(
            product_id=product_id,
            image_data=contents
        )

        if success:
            return {
                "success": True,
                "message": "图片索引成功",
                "product_id": product_id,
                "filename": file.filename
            }
        else:
            raise HTTPException(status_code=500, detail="图片索引失败")

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"图片索引错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/batch/vectorize")
async def batch_vectorize(
    product_ids: List[int],
    overwrite: bool = False
):
    """
    批量向量化商品图片（同步执行）

    Args:
        product_ids: 商品ID列表
        overwrite: 是否覆盖已有向量

    Returns:
        处理结果统计
    """
    image_vector_service = get_image_vector_service()

    results = {
        "total": len(product_ids),
        "success": 0,
        "failed": 0,
        "skipped": 0,
        "details": []
    }

    for product_id in product_ids:
        try:
            # 检查是否已存在向量
            if not overwrite:
                is_indexed = await image_vector_service.is_product_indexed(product_id)
                if is_indexed:
                    results["skipped"] += 1
                    results["details"].append({
                        "product_id": product_id,
                        "status": "skipped",
                        "message": "已存在向量，跳过"
                    })
                    continue

            # 获取商品信息
            product = await execute_query(
                "SELECT * FROM products WHERE id = $1",
                product_id,
                fetch="one"
            )

            if not product:
                results["failed"] += 1
                results["details"].append({
                    "product_id": product_id,
                    "status": "failed",
                    "error": "商品不存在"
                })
                continue

            # TODO: 从商品获取图片数据
            # 这里需要根据实际的图片存储方式来获取图片
            # 如果是 URL，需要下载；如果是本地路径，需要读取文件

            results["skipped"] += 1
            results["details"].append({
                "product_id": product_id,
                "status": "skipped",
                "message": "图片获取功能待实现（需要配置图片存储）"
            })

        except Exception as e:
            results["failed"] += 1
            results["details"].append({
                "product_id": product_id,
                "status": "failed",
                "error": str(e)
            })

    return results


@router.post("/batch/index")
async def batch_index_products(
    product_ids: Optional[List[int]] = None,
    batch_size: int = 50,
    overwrite: bool = False,
    async_mode: bool = True
):
    """
    批量建立商品图片索引（支持异步）

    Args:
        product_ids: 商品ID列表（为空则处理所有商品）
        batch_size: 每批处理数量
        overwrite: 是否覆盖已有索引
        async_mode: 是否异步执行（默认True）

    Returns:
        任务信息或处理结果
    """
    try:
        if async_mode:
            # 异步模式：提交到Celery任务队列
            from app.tasks.worker import celery_app

            task = celery_app.send_task(
                'tasks.image.batch_index',
                kwargs={
                    'product_ids': product_ids,
                    'batch_size': batch_size,
                    'overwrite': overwrite
                }
            )

            return {
                "success": True,
                "message": "批量索引任务已提交",
                "task_id": task.id,
                "task_status": "PENDING",
                "check_url": f"/api/v1/tasks/status/{task.id}"
            }
        else:
            # 同步模式：直接执行
            from app.tasks.image_tasks import batch_index_product_images, index_all_products

            if product_ids is None:
                result = index_all_products(batch_size=batch_size, overwrite=overwrite)
            else:
                result = batch_index_product_images(product_ids, overwrite=overwrite)

            return {
                "success": True,
                "message": "批量索引完成",
                "result": result
            }

    except Exception as e:
        logger.error(f"批量索引提交失败: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ==================== 测试接口 ====================

@router.post("/ocr")
async def recognize_text(
    file: UploadFile = File(..., description="要识别文字的图片"),
    return_details: bool = Form(False, description="是否返回文字位置信息")
):
    """
    OCR文字识别接口

    识别图片中的文字内容

    请求格式：multipart/form-data
    - file: 图片文件
    - return_details: 是否返回文字位置信息（默认False）

    返回：
    - text: 识别出的完整文字
    - confidence: 平均置信度
    - key_info: 提取的关键信息（价格、品牌、型号、参数）
    - boxes: 文字框位置（仅当return_details=True时）
    """
    try:
        contents = await file.read()
        if len(contents) > 10 * 1024 * 1024:  # 10MB
            raise HTTPException(status_code=400, detail="图片过大，最大10MB")

        ocr_service = get_ocr_service()
        ocr_result = await ocr_service.recognize_image(contents, return_details=return_details)

        # 提取关键信息
        key_info = ocr_service.extract_key_info(ocr_result.text)

        return {
            "success": bool(ocr_result.text),
            "text": ocr_result.text,
            "confidence": round(ocr_result.confidence, 3),
            "key_info": key_info,
            "boxes": ocr_result.boxes if return_details else None,
            "text_length": len(ocr_result.text),
            "message": "识别成功" if ocr_result.text else "未识别到文字"
        }

    except Exception as e:
        logger.error(f"OCR识别错误: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/test/encode")
async def test_encode(file: UploadFile = File(...)):
    """
    测试图片编码

    返回图片信息和向量维度
    """
    try:
        contents = await file.read()

        image_service = get_image_embedding_service()

        # 获取图片信息
        from PIL import Image
        img = Image.open(io.BytesIO(contents))
        info = {
            "format": img.format,
            "mode": img.mode,
            "size": img.size,
            "file_size": len(contents)
        }

        # 编码图片
        vector = await image_service.encode_image(contents)

        return {
            "filename": file.filename,
            "image_info": info,
            "vector_dimension": len(vector),
            "vector_sample": vector[:5],  # 前5个值
            "message": "图片编码成功"
        }

    except Exception as e:
        logger.error(f"测试编码错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/test/models")
async def list_models():
    """
    列出可用的CLIP模型
    """
    from app.services.image_embedding import ImageEmbeddingService

    return {
        "available_models": ImageEmbeddingService.MODELS,
        "current_model": "ViT-B-32",
        "device": get_image_embedding_service().device
    }


@router.get("/stats")
async def get_vector_stats():
    """
    获取图片向量统计信息

    Returns:
        Collection统计信息
    """
    try:
        image_vector_service = get_image_vector_service()
        stats = await image_vector_service.get_collection_stats()

        # 添加Milvus连接信息
        from app.config import settings
        stats["milvus_host"] = settings.MILVUS_HOST
        stats["milvus_port"] = settings.MILVUS_PORT

        return stats

    except Exception as e:
        logger.error(f"获取统计信息错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/admin/batch-index")
async def admin_batch_index(
    limit: int = 100,
    overwrite: bool = False
):
    """
    管理员接口：批量建立图片索引

    Args:
        limit: 限制数量（默认100）
        overwrite: 是否覆盖已有索引

    Returns:
        索引结果
    """
    try:
        from app.services.image_vector import get_image_vector_service
        from app.database.postgres import execute_query
        from PIL import Image, ImageDraw, ImageFont
        import io
        import colorsys
        import random

        vector_service = get_image_vector_service()

        # 获取商品列表
        products = await execute_query(
            "SELECT * FROM products ORDER BY id LIMIT $1",
            limit,
            fetch="all"
        )

        results = {
            "total": len(products),
            "success": 0,
            "failed": 0,
            "skipped": 0
        }

        for product in products:
            try:
                product_id = product["id"]

                # 检查是否已索引
                if not overwrite:
                    is_indexed = await vector_service.is_product_indexed(product_id)
                    if is_indexed:
                        results["skipped"] += 1
                        continue

                # 生成占位图片
                random.seed(product_id)
                hue = random.randint(0, 360)
                saturation = random.randint(20, 40)
                lightness = random.randint(75, 90)

                rgb = colorsys.hls_to_rgb(hue/360, lightness/100, saturation/100)
                bg_color = tuple(int(c * 255) for c in rgb)

                img = Image.new('RGB', (224, 224), bg_color)
                draw = ImageDraw.Draw(img)

                # 绘制品牌首字母
                brand_initial = product.get("brand", "P")[0]
                try:
                    font = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 80)
                except:
                    font = ImageFont.load_default()

                bbox = draw.textbbox((0, 0), brand_initial, font=font)
                x = (224 - (bbox[2] - bbox[0])) // 2
                y = (224 - (bbox[3] - bbox[1])) // 2 - 20
                draw.text((x, y), brand_initial, fill=(100, 100, 100), font=font)

                # 绘制商品名
                name = product.get("name", "")[:8]
                try:
                    font_small = ImageFont.truetype("/System/Library/Fonts/Helvetica.ttc", 16)
                except:
                    font_small = ImageFont.load_default()

                bbox = draw.textbbox((0, 0), name, font=font_small)
                x = (224 - (bbox[2] - bbox[0])) // 2
                draw.text((x, 180), name, fill=(100, 100, 100), font=font_small)

                # 转为bytes
                output = io.BytesIO()
                img.save(output, format='JPEG', quality=85)
                image_data = output.getvalue()

                # 建立索引
                success = await vector_service.index_product_image(
                    product_id=product_id,
                    image_data=image_data
                )

                if success:
                    results["success"] += 1
                else:
                    results["failed"] += 1

            except Exception as e:
                logger.error(f"索引失败 {product.get('name')}: {e}")
                results["failed"] += 1

        return results

    except Exception as e:
        logger.error(f"批量索引错误: {e}")
        raise HTTPException(status_code=500, detail=str(e))
