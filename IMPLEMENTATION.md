# 用户查询处理流程 - 完整实现

## 系统架构总览

```
┌─────────────────────────────────────────────────────────────────────────────┐
│                           用户查询处理流程                                    │
└─────────────────────────────────────────────────────────────────────────────┘
用户输入（文字/图片）
        ↓
┌─────────────────────────────────────────────────────────────────┐
│ 1. 预处理层                                                      │
│ • 文字：清洗、分词、意图识别                                     │
│ • 图片：压缩、格式转换、OCR（如需要）                            │
└─────────────────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────────────────┐
│ 2. 意图识别层                                                    │
│ • 意图分类：商品搜索、比价、咨询、投诉                            │
│ • 实体提取：品类、品牌、价格区间、需求特征                       │
│ • 模式：规则引擎 + LLM分类                                       │
└─────────────────────────────────────────────────────────────────┘
        ↓
    ┌───┴───┐
    │       │
    ↓       ↓
商品搜索  对话咨询
    │       │
    ↓       ↓
┌─────────────────────────────────────────────────────────────────┐
│ 3. RAG检索层（核心）                                             │
│                                                                  │
│  ┌──────────────┐    ┌──────────────┐    ┌──────────────┐     │
│  │ 向量检索             │ →  │ 混合排序               │ →  │ LLM精排     │     │
│  │ 向量相似度              │    │ 向量+关键词             │    │ 用户画像感知 │     │
│  └──────────────┘    └──────────────┘    └──────────────┘     │
└─────────────────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────────────────┐
│ 4. 知识增强层                                                    │
│ • 商品信息补充（从PostgreSQL）                                   │
│ • 评价摘要生成（从Milvus检索评测向量）                           │
│ • 专业评测匹配（从Milvus检索评测向量）                           │
└─────────────────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────────────────┐
│ 5. 决策辅助层                                                    │
│ • 优缺点对比（表格化）                                           │
│ • 购买建议生成（LLM推理）                                        │
│ • 避坑提醒（知识库匹配）                                         │
│ • 决策树可视化（透明化过程）                                     │
└─────────────────────────────────────────────────────────────────┘
        ↓
┌─────────────────────────────────────────────────────────────────┐
│ 6. 响应生成层                                                    │
│ • 流式输出（SSE）                                                │
│ • 来源引用（可信度）                                             │
│ • 多模态响应（图文混排）                                         │
│ • 反馈收集（质量闭环）                                           │
└─────────────────────────────────────────────────────────────────┘
        ↓
    返回用户
```

## 各层实现文件对照

| 层级 | 功能模块 | 实现文件 | 状态 |
|-----|---------|---------|------|
| **1. 预处理层** | 意图识别 | `intent.py` | ✅ |
| | 图片预处理 | `image_preprocessing.py` | ✅ |
| | OCR识别 | `ocr.py` | ✅ |
| **2. 意图识别层** | 规则引擎 | `intent.py:RuleEngine` | ✅ |
| | LLM分类 | `intent.py:LLMClassifier` | ✅ |
| | 实体提取 | `intent.py:extract_entities` | ✅ |
| **3. RAG检索层** | 向量检索 | `rag.py:_search_products` | ✅ |
| | 混合排序 | `rag.py:_search_products` | ✅ |
| | **LLM精排** | `rag.py:rerank` | ✅ |
| **4. 知识增强层** | 商品信息 | `agent.py:_handle_shopping` | ✅ |
| | 知识检索 | `knowledge_base.py` | ✅ |
| **5. 决策辅助层** | 优缺点对比 | `decision.py` | ✅ |
| | 购买建议 | `agent.py:_generate_recommendation_response` | ✅ |
| | 决策树可视化 | `decision_tree.py` | ✅ |
| **6. 响应生成层** | SSE流式输出 | `chat.py:/stream` | ✅ |
| | 来源引用 | `chat.py:sources` | ✅ |
| | 质量反馈闭环 | `evaluation.py` | ✅ |
| **多模态处理** | 图片预处理 | `image_preprocessing.py` | ✅ |
| | 图片向量化（CLIP） | `image_embedding.py` | ✅ |
| | 图片向量存储（Milvus） | `image_vector.py` | ✅ **新增** |
| | 以图搜图API | `image_search.py:/upload` | ✅ **完善** |
| | OCR文字识别 | `ocr.py` | ✅ |

## 关键代码片段

### 1. 图片预处理
```python
# app/services/image_preprocessing.py
preprocessor = ImagePreprocessor(max_size=(1920, 1920), quality=85)
result = await preprocessor.process(image_data)
# 自动压缩、格式转换为WebP
```

### 2. LLM精排
```python
# app/services/rag.py
rerank_result = await self.rag_retriever.rerank(
    results=rag_result,
    query=message,
    user_context={
        "skin_type": "干性",
        "budget": 1000
    }
)
# 根据用户画像对检索结果重新评分排序
```

### 3. 完整Agent流程
```python
# app/services/agent.py
async def chat(message, session_id):
    # 1. 意图识别
    intent = await self.intent_service.recognize(message)

    # 2. RAG检索（召回更多）
    rag_result = await self.rag_retriever.retrieve(query, top_k=10)

    # 3. LLM精排（用户画像感知）
    reranked = await self.rag_retriever.rerank(rag_result, query, user_profile)

    # 4. 决策树可视化
    decision_tree = await self.decision_visualizer.analyze_and_build_tree(...)

    # 5. 流式返回
    return response_with_decision_process
```

### 4. 多模态图片处理流程
```python
# app/services/image_vector.py
async def search_similar_images(query_image, top_k=10):
    # 1. 图片预处理（压缩、格式转换）
    preprocessor = get_image_preprocessor()
    processed = await preprocessor.process(query_image)

    # 2. 图片向量化（CLIP）
    vector = await embedding_service.encode_image(processed["data"])

    # 3. Milvus向量搜索
    results = milvus_manager.search_vectors(
        collection_name="product_image_vectors",
        query_vector=vector,
        limit=top_k
    )

    # 4. 结合OCR结果增强
    # OCR识别品牌、价格等信息用于过滤
    return enhanced_results
```

## API端点

```
POST /api/v1/chat/stream       # 流式对话（完整流程）
POST /api/v1/upload/image      # 图片上传（含预处理）
POST /api/v1/documents/upload  # 文档上传（知识库构建）
POST /api/v1/evaluation/feedback # 质量反馈
GET  /api/v1/evaluation/stats    # 质量统计

# 多模态图片处理（新增）
POST /api/v1/image-search/upload      # 以图搜图（支持OCR）
POST /api/v1/image-search/index       # 建立图片向量索引
POST /api/v1/image-search/search-by-text  # 文本搜图
POST /api/v1/image-search/ocr         # OCR文字识别
GET  /api/v1/image-search/stats       # 向量库统计
```
