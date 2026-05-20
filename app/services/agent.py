"""
智能对话Agent服务

整合RAG、商品搜索、决策辅助等功能
提供统一的对话处理能力
支持多轮对话上下文
"""

from typing import List, Dict, Any, Optional, Tuple, AsyncGenerator
from datetime import datetime
import logging

from app.services.llm import get_llm_service
from app.services.intent import get_intent_service, IntentResult
from app.services.rag import get_rag_retriever
from app.services.decision import get_comparison_service, get_recommendation_service
from app.services.conversation import get_conversation_service, ConversationContext
from app.services.decision_tree import get_decision_visualizer
from app.services.image_preprocessing import get_image_preprocessor
from app.services.prompts import (
    AGENT_SYSTEM_PROMPT,
    SHOPPING_RECOMMEND_PROMPT,
    CHITCHAT_PROMPT,
    build_profile_hint,
    format_product_info,
    get_product_fact_override,
)
from app.database.postgres import execute_query

logger = logging.getLogger(__name__)


class ShoppingAgent:
    """
    智能导购Agent

    核心功能：
    1. 理解用户需求（意图识别）
    2. 检索相关信息（RAG + 商品搜索）
    3. 分析决策（对比推荐）
    4. 生成回复（LLM）
    5. 记住上下文（多轮对话）
    """

    @staticmethod
    def _format_db_product(product: Dict[str, Any], score: float = 98.0, reason: str = "") -> Dict[str, Any]:
        return {
            "id": product["id"],
            "name": product["name"],
            "brand": product.get("brand"),
            "category": product.get("category"),
            "price": float(product["price"]) if product.get("price") is not None else None,
            "description": product.get("description", ""),
            "tags": product.get("tags", []),
            "stock": product.get("stock"),
            "match_score": score,
            "relevance": score,
            "rerank_reason": reason or "命中明确商品名，优先按单品意图推荐。"
        }

    @staticmethod
    def _merge_products(primary: List[Dict[str, Any]], secondary: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        merged: List[Dict[str, Any]] = []
        seen = set()
        for item in primary + secondary:
            item_id = item.get("id")
            if item_id in seen:
                continue
            seen.add(item_id)
            merged.append(item)
        return merged

    def __init__(self):
        """初始化Agent"""
        self.llm_service = get_llm_service()
        self.intent_service = get_intent_service()
        self.rag_retriever = get_rag_retriever()
        self.comparison_service = get_comparison_service()
        self.recommendation_service = get_recommendation_service()
        self.conversation_service = get_conversation_service()
        self.decision_visualizer = get_decision_visualizer()
        self.image_preprocessor = get_image_preprocessor()
        logger.info("✅ 智能导购Agent初始化成功")

    async def chat(
        self,
        message: str,
        session_id: Optional[str] = None,
        context: Optional[Dict] = None
    ) -> Dict[str, Any]:
        """
        处理用户消息（支持多轮对话上下文）

        Args:
            message: 用户消息
            session_id: 会话ID（用于多轮对话）
            context: 额外上下文信息

        Returns:
            Agent响应结果
        """
        # 生成或使用提供的session_id
        if not session_id:
            session_id = f"session_{datetime.now().timestamp()}"

        # 1. 加载对话上下文
        conv_context = await self.conversation_service.get_context(session_id)

        # 2. 意图识别
        intent_result = await self.intent_service.recognize(message)

        compare_keywords = ["对比", "比较", "哪个好", "怎么选", "还是", "vs", "二选一"]
        recommend_keywords = ["推荐", "适合", "想买", "值得买", "选"]
        detected_products = intent_result.entities.get("products", [])
        if len(detected_products) >= 2 and any(keyword in message for keyword in compare_keywords):
            intent_result.intent = "product_compare"
        elif (
            intent_result.intent == "unknown"
            and any(keyword in message for keyword in recommend_keywords)
            and (
                intent_result.entities.get("category")
                or intent_result.entities.get("brand")
                or detected_products
            )
        ):
            intent_result.intent = "product_recommend"

        logger.info(f"意图识别: {intent_result.intent} (置信度: {intent_result.confidence})")
        logger.info(f"提取实体: {intent_result.entities}")
        logger.info(f"用户画像: {conv_context.get_profile_hint()}")

        # 3. 更新用户画像
        await self.conversation_service.update_profile(session_id, intent_result)

        # 4. 保存用户消息
        await self.conversation_service.add_message(
            session_id, "user", message, intent_result.intent
        )

        # 5. 根据意图类型处理
        if intent_result.intent == "greeting":
            response = await self._handle_greeting(conv_context)

        elif intent_result.intent == "chitchat":
            response = await self._handle_chitchat(message, conv_context)

        elif intent_result.intent == "product_compare":
            result = await self._handle_compare(intent_result, conv_context)
            # 保存助手回复
            await self.conversation_service.add_message(
                session_id, "assistant", result["response"], intent_result.intent
            )
            return result

        elif intent_result.intent in ["product_search", "product_recommend", "purchase_advice"]:
            result = await self._handle_shopping(intent_result, message, conv_context)
            # 保存助手回复
            await self.conversation_service.add_message(
                session_id, "assistant", result["response"], intent_result.intent
            )
            return result

        elif intent_result.intent == "price_inquiry":
            result = await self._handle_price_inquiry(intent_result, conv_context)
            # 保存助手回复
            await self.conversation_service.add_message(
                session_id, "assistant", result["response"], intent_result.intent
            )
            return result

        else:
            # 使用RAG增强的通用回复
            result = await self._handle_rag_query(message, intent_result, conv_context)
            # 保存助手回复
            await self.conversation_service.add_message(
                session_id, "assistant", result["response"], intent_result.intent
            )
            return result

        # 保存助手回复（简单意图）
        await self.conversation_service.add_message(
            session_id, "assistant", response, intent_result.intent
        )

        return self._format_response(response, intent_result, source_type="rule")

    async def chat_stream_events(
        self,
        message: str,
        session_id: Optional[str] = None,
        context: Optional[Dict] = None,
        intent_result: Optional[IntentResult] = None
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """
        处理用户消息并尽早产出可渲染事件。

        非流式 chat 会等检索、排序、LLM 生成全部完成后才返回；这里把主链路拆成
        阶段事件 + 商品/引用事件 + LLM token，避免前端长时间空白。
        """
        if not session_id:
            session_id = f"session_{datetime.now().timestamp()}"

        conv_context = await self.conversation_service.get_context(session_id)

        yield {"event": "stage", "data": {"message": "理解你的需求", "status": "active"}}
        if intent_result is None:
            intent_result = await self.intent_service.recognize(message)

        compare_keywords = ["对比", "比较", "哪个好", "怎么选", "还是", "vs", "二选一"]
        recommend_keywords = ["推荐", "适合", "想买", "值得买", "选"]
        detected_products = intent_result.entities.get("products", [])
        if len(detected_products) >= 2 and any(keyword in message for keyword in compare_keywords):
            intent_result.intent = "product_compare"
        elif (
            intent_result.intent == "unknown"
            and any(keyword in message for keyword in recommend_keywords)
            and (
                intent_result.entities.get("category")
                or intent_result.entities.get("brand")
                or detected_products
            )
        ):
            intent_result.intent = "product_recommend"

        yield {
            "event": "intent",
            "data": {
                "intent": intent_result.intent,
                "confidence": intent_result.confidence,
                "entities": intent_result.entities
            }
        }
        if intent_result.scenario_intent:
            yield {
                "event": "scenario_intent",
                "data": {
                    "scenario_intent": intent_result.scenario_intent,
                    "priority": intent_result.priority
                }
            }

        await self.conversation_service.update_profile(session_id, intent_result)
        await self.conversation_service.add_message(
            session_id, "user", message, intent_result.intent
        )

        if intent_result.intent == "greeting":
            response = await self._handle_greeting(conv_context)
            yield {"event": "message", "data": {"content": response, "done": False}}
            await self.conversation_service.add_message(session_id, "assistant", response, intent_result.intent)
            yield {"event": "end", "data": {"metadata": {"source_type": "rule"}}}
            return

        if intent_result.intent == "chitchat":
            yield {"event": "stage", "data": {"message": "整理一句自然回复", "status": "active"}}
            response = await self._handle_chitchat(message, conv_context)
            yield {"event": "message", "data": {"content": response, "done": False}}
            await self.conversation_service.add_message(session_id, "assistant", response, intent_result.intent)
            yield {"event": "end", "data": {"metadata": {"source_type": "llm"}}}
            return

        if intent_result.intent == "product_compare":
            async for event in self._stream_compare(intent_result, conv_context):
                yield event
            return

        if intent_result.intent in ["product_search", "product_recommend", "purchase_advice"]:
            async for event in self._stream_shopping(intent_result, message, conv_context):
                yield event
            return

        if intent_result.intent == "price_inquiry":
            result = await self._handle_price_inquiry(intent_result, conv_context)
            for event_name in ["products", "citations", "pitfalls", "decision_process"]:
                key = event_name if event_name != "decision_process" else "decision_process"
                if result.get(key):
                    yield {"event": event_name, "data": {key: result[key]}}
            yield {"event": "message", "data": {"content": result["response"], "done": False}}
            await self.conversation_service.add_message(session_id, "assistant", result["response"], intent_result.intent)
            yield {"event": "end", "data": {"metadata": result.get("metadata", {})}}
            return

        yield {"event": "stage", "data": {"message": "检索相关资料", "status": "active"}}
        result = await self._handle_rag_query(message, intent_result, conv_context)
        if result.get("products"):
            yield {"event": "products", "data": {"products": result["products"]}}
        if result.get("citations"):
            yield {"event": "citations", "data": {"citations": result["citations"]}}
        if result.get("pitfalls"):
            yield {"event": "pitfalls", "data": {"pitfalls": result["pitfalls"]}}
        yield {"event": "message", "data": {"content": result["response"], "done": False}}
        await self.conversation_service.add_message(session_id, "assistant", result["response"], intent_result.intent)
        yield {"event": "end", "data": {"metadata": result.get("metadata", {})}}

    async def _stream_compare(
        self,
        intent_result: IntentResult,
        context: ConversationContext
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """流式处理商品对比。"""
        yield {"event": "stage", "data": {"message": "定位要对比的商品", "status": "active"}}
        entities = intent_result.entities
        product_names = entities.get("products", [])

        if not product_names and context.mentioned_products:
            product_ids = [p["id"] for p in context.mentioned_products[:3]]
        else:
            product_ids = []
            if product_names:
                query_parts = []
                query_args = []
                for i, name in enumerate(product_names[:5]):
                    query_parts.append(f"name LIKE ${i+1}")
                    query_args.append(f"%{name}%")
                if query_parts:
                    results = await execute_query(
                        f"SELECT DISTINCT id FROM products WHERE {' OR '.join(query_parts)} LIMIT 10",
                        *query_args,
                        fetch="all"
                    )
                    product_ids = [r["id"] for r in results]

        if len(product_ids) < 2:
            category = entities.get("category") or (
                context.user_profile.get("preferred_categories", ["手机"])[0]
            )
            products = await execute_query(
                "SELECT * FROM products WHERE category = $1 LIMIT 5",
                category,
                fetch="all"
            )
            product_ids = [p["id"] for p in products]

        if len(product_ids) < 2:
            response = "请问你想对比哪两款商品？可以直接发商品名，例如“安热沙金瓶和兰蔻空气感怎么选”。"
            yield {"event": "message", "data": {"content": response, "done": False}}
            await self.conversation_service.add_message(context.session_id, "assistant", response, intent_result.intent)
            yield {"event": "end", "data": {"metadata": {"source_type": "rule"}}}
            return

        yield {"event": "stage", "data": {"message": "读取商品事实与价格口径", "status": "active"}}
        comparison = await self.comparison_service.compare_products(product_ids[:5])
        products = comparison["products"]
        yield {"event": "products", "data": {"products": products}}
        yield {"event": "comparison", "data": {"comparison": comparison}}

        from app.services.prompts import PRODUCT_COMPARE_PROMPT, format_comparison_table

        prompt = PRODUCT_COMPARE_PROMPT.format(
            products_info=format_comparison_table(products),
            user_focus=context.get_profile_hint() or "综合对比"
        )
        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]

        yield {"event": "stage", "data": {"message": "生成对比结论", "status": "active"}}
        full_response = ""
        try:
            async for chunk in self.llm_service.chat_stream(messages, temperature=0.7):
                full_response += chunk
                yield {"event": "message", "data": {"content": chunk, "done": False}}
        except Exception as e:
            logger.warning(f"流式对比生成失败，使用非流式兜底: {e}")
            full_response = await self._generate_compare_response(comparison, context.get_profile_hint())
            yield {"event": "message", "data": {"content": full_response, "done": False}}

        await self.conversation_service.add_message(context.session_id, "assistant", full_response, intent_result.intent)
        yield {
            "event": "end",
            "data": {
                "metadata": {
                    "source_type": "decision_stream",
                    "timestamp": datetime.now().isoformat()
                }
            }
        }

    async def _stream_shopping(
        self,
        intent_result: IntentResult,
        message: str,
        context: ConversationContext
    ) -> AsyncGenerator[Dict[str, Any], None]:
        """流式处理搜索、推荐、购买建议。"""
        entities = intent_result.entities
        profile = context.user_profile
        requirements = {
            "use_case": entities.get("use_case") or profile.get("use_case") or "通用",
            "priorities": []
        }

        budget = entities.get("budget") or profile.get("budget")
        if budget:
            requirements["budget"] = budget

        preferred_brands = profile.get("preferred_brands", [])
        if "brand" in entities:
            brand = entities["brand"]
            if brand not in preferred_brands:
                preferred_brands.append(brand)
        if preferred_brands:
            requirements["preferences"] = {"brand": preferred_brands[0]}

        preferred_cats = profile.get("preferred_categories", [])
        category = entities.get("category") or (preferred_cats[0] if preferred_cats else None)
        exact_product_name = entities.get("product_name")

        rag_filters = {}
        if category:
            rag_filters["category"] = category
        if budget:
            rag_filters["price_max"] = budget

        yield {"event": "stage", "data": {"message": "检索知识库和商品库", "status": "active"}}
        rag_result = await self.rag_retriever.retrieve(
            query=message,
            filters=rag_filters or None,
            top_k=10,
            search_products=True,
            search_knowledge=True
        )
        if rag_result.get("citations"):
            yield {"event": "citations", "data": {"citations": rag_result["citations"]}}
        if rag_result.get("pitfalls"):
            yield {"event": "pitfalls", "data": {"pitfalls": rag_result["pitfalls"]}}

        user_context = {
            "skin_type": profile.get("skin_type") or (entities.get("skin_types") or [None])[0],
            "skin_concerns": profile.get("skin_concerns", []) or entities.get("skin_concerns", []),
            "budget": budget,
            "preferred_brands": preferred_brands
        }
        user_context = {k: v for k, v in user_context.items() if v is not None}

        yield {"event": "stage", "data": {"message": "按肤质、场景和预算排序", "status": "active"}}
        rerank_result = await self.rag_retriever.rerank(
            results=rag_result,
            query=message,
            user_context=user_context
        )

        knowledge_context = ""
        if rerank_result.get("knowledge"):
            knowledge_context = "\n".join([
                f"- {k['title']}: {k['content'][:100]}..."
                for k in rerank_result["knowledge"][:2]
            ])

        if rerank_result.get("products"):
            ranked_products = rerank_result["products"][:5]
        else:
            recommendation = await self.recommendation_service.get_recommendation(
                requirements=requirements,
                category=category,
                budget=budget,
                top_k=3
            )
            ranked_products = recommendation["recommendations"]

        if exact_product_name:
            exact_hits = await execute_query(
                """
                SELECT *
                FROM products
                WHERE name ILIKE $1
                ORDER BY
                    CASE
                        WHEN name = $2 THEN 0
                        WHEN name ILIKE $3 THEN 1
                        ELSE 2
                    END,
                    id DESC
                LIMIT 3
                """,
                f"%{exact_product_name}%",
                exact_product_name,
                f"%{entities.get('product_alias', exact_product_name)}%",
                fetch="all"
            )
            if exact_hits:
                exact_products = [
                    self._format_db_product(
                        product,
                        score=99.0,
                        reason=f"命中明确单品「{entities.get('product_alias', exact_product_name)}」，优先展示该商品。"
                    )
                    for product in exact_hits
                ]
                ranked_products = self._merge_products(exact_products, ranked_products)

        if ranked_products:
            latest_context = await self.conversation_service.get_context(context.session_id)
            if not isinstance(latest_context.mentioned_products, list):
                latest_context.mentioned_products = []
            latest_context.mentioned_products.extend(ranked_products)
            await self.conversation_service.save_context(latest_context)
            context = latest_context
            yield {"event": "products", "data": {"products": ranked_products}}
        else:
            fallback = self._build_no_product_match_reply(
                message=message,
                category=category,
                budget=budget,
                knowledge=knowledge_context
            )
            for chunk in [fallback[i:i + 24] for i in range(0, len(fallback), 24)]:
                yield {"event": "message", "data": {"content": chunk, "done": False}}
            await self.conversation_service.add_message(context.session_id, "assistant", fallback, intent_result.intent)
            yield {
                "event": "end",
                "data": {
                    "metadata": {
                        "source_type": "knowledge_only_fallback",
                        "timestamp": datetime.now().isoformat(),
                        "has_citations": bool(rag_result.get("citations")),
                        "has_pitfalls": bool(rag_result.get("pitfalls"))
                    }
                }
            }
            return

        final_recommendation = ranked_products[0] if ranked_products else {}
        decision_tree = None
        if ranked_products:
            intent_dict = {
                "intent": intent_result.intent,
                "confidence": intent_result.confidence,
                "category": category,
                "budget": budget,
                "preferences": {"brands": preferred_brands} if preferred_brands else []
            }
            decision_tree = await self.decision_visualizer.analyze_and_build_tree(
                session_id=context.session_id,
                user_query=message,
                intent_result=intent_dict,
                retrieved_products=ranked_products,
                final_recommendation=final_recommendation
            )
            yield {"event": "decision_process", "data": {"decision_process": decision_tree.to_dict()}}

        product_info = "\n".join([format_product_info(r) for r in ranked_products[:3]]) or "暂无直接命中的商品，请结合下面的知识依据给出购买判断。"
        profile_hint = context.get_profile_hint()
        profile_section = f"\n### 👤 用户画像\n{profile_hint}" if profile_hint else ""
        prompt = SHOPPING_RECOMMEND_PROMPT.format(
            user_request=message,
            profile_section=profile_section,
            product_info=product_info,
            knowledge_section=knowledge_context if knowledge_context else "暂无相关知识"
        )
        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]

        yield {"event": "stage", "data": {"message": "生成推荐结论", "status": "active"}}
        full_response = ""
        try:
            async for chunk in self.llm_service.chat_stream(messages, temperature=0.7):
                full_response += chunk
                yield {"event": "message", "data": {"content": chunk, "done": False}}
        except Exception as e:
            logger.warning(f"流式推荐生成失败，使用本地兜底: {e}")
            full_response = self._build_local_recommendation_fallback(
                message=message,
                recommendations=ranked_products,
                knowledge=knowledge_context
            )
            yield {"event": "message", "data": {"content": full_response, "done": False}}

        await self.conversation_service.add_message(context.session_id, "assistant", full_response, intent_result.intent)
        yield {
            "event": "end",
            "data": {
                "metadata": {
                    "source_type": "hybrid_rerank_stream",
                    "timestamp": datetime.now().isoformat(),
                    "has_citations": bool(rag_result.get("citations")),
                    "has_pitfalls": bool(rag_result.get("pitfalls"))
                }
            }
        }

    async def _handle_greeting(self, context: ConversationContext) -> str:
        """处理问候（使用优化的Prompt，根据上下文个性化）"""
        interaction_count = context.user_profile.get("interaction_count", 0)

        if interaction_count <= 1:
            # 首次访问
            return """你好！我是你的智能购物顾问 🛒

我可以帮你：
- 🔍 **找商品**：告诉我你的需求，我帮你筛选
- 📊 **做对比**：拿不准选哪个，我帮你分析
- 💡 **给建议**：不知道怎么选，我给你推荐
- 📚 **解疑惑**：对商品有疑问，我帮你解答

请问有什么可以帮你的？"""
        else:
            # 回访用户
            profile_hint = build_profile_hint(context.user_profile)
            last_interest = context.user_profile.get("preferred_categories", ["购物"])[0]

            return f"""欢迎回来！👋

{f"**你的偏好**：{profile_hint}" if profile_hint else ""}

你之前关注过 **{last_interest}**，要继续了解吗？还是有新的购物需求？

我可以继续帮你：
- 🔍 搜索商品
- 💡 推荐好物
- 📊 对比产品
- 📚 解答疑问"""

    async def _handle_chitchat(self, message: str, context: ConversationContext) -> str:
        """处理闲聊（带上下文，使用优化Prompt）"""
        profile_hint = build_profile_hint(context.user_profile)
        conversation_summary = context.get_context_summary(max_messages=3)

        prompt = CHITCHAT_PROMPT.format(
            profile_hint=profile_hint,
            conversation_summary=conversation_summary or "暂无对话历史",
            user_message=message
        )

        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]
        return await self.llm_service.chat(messages, temperature=0.8)

    async def _handle_compare(
        self,
        intent_result: IntentResult,
        context: ConversationContext
    ) -> Dict[str, Any]:
        """处理商品对比（使用上下文）"""
        entities = intent_result.entities

        # 尝试从实体中提取商品名称
        product_names = entities.get("products", [])

        # 如果没有明确商品，从上下文中找
        if not product_names and context.mentioned_products:
            # 使用之前提到的商品
            product_ids = [p["id"] for p in context.mentioned_products[:3]]
        else:
            # 根据商品名称查找ID（优化：批量查询，避免N+1）
            product_ids = []
            if product_names:
                # 使用UNION ALL批量查询，避免N+1问题
                placeholders = ",".join([f"%({i})s" for i in range(len(product_names))])
                # 构建批量LIKE查询
                like_conditions = " OR ".join([f"name LIKE %{i}s" for i in range(len(product_names))])
                params = {f"{i}": f"%{name}%" for i, name in enumerate(product_names[:5])}

                # 使用单个查询获取所有匹配商品
                if params:
                    query_parts = []
                    query_args = []
                    for i, name in enumerate(product_names[:5]):
                        query_parts.append(f"name LIKE ${i+1}")
                        query_args.append(f"%{name}%")

                    if query_parts:
                        combined_query = " OR ".join(query_parts)
                        results = await execute_query(
                            f"SELECT DISTINCT id FROM products WHERE {combined_query} LIMIT 10",
                            *query_args,
                            fetch="all"
                        )
                        product_ids = [r["id"] for r in results]

        # 如果商品不足，搜索相关商品
        if len(product_ids) < 2:
            category = entities.get("category") or (
                context.user_profile.get("preferred_categories", ["手机"])[0]
            )
            products = await execute_query(
                "SELECT * FROM products WHERE category = $1 LIMIT 5",
                category,
                fetch="all"
            )
            product_ids = [p["id"] for p in products]

        # 执行对比
        if len(product_ids) >= 2:
            comparison = await self.comparison_service.compare_products(product_ids[:5])

            # 生成回复
            response = await self._generate_compare_response(
                comparison,
                context.get_profile_hint()
            )

            return self._format_response(
                response,
                intent_result,
                products=comparison["products"],
                comparison_data=comparison,
                source_type="decision"
            )
        else:
            response = "请问您想对比哪些商品？可以告诉我商品名称或类别。"
            return self._format_response(response, intent_result, source_type="rule")

    async def _handle_shopping(
        self,
        intent_result: IntentResult,
        message: str,
        context: ConversationContext
    ) -> Dict[str, Any]:
        """
        处理购物需求（搜索、推荐）

        整合RAG检索 + 商品搜索 + 决策辅助 + 用户画像
        """
        entities = intent_result.entities
        profile = context.user_profile

        # 1. 构建需求参数（结合实体和用户画像）
        requirements = {
            "use_case": entities.get("use_case") or profile.get("use_case") or "通用",
            "priorities": []
        }

        # 添加预算（优先使用当前请求，否则使用历史预算）
        budget = entities.get("budget") or profile.get("budget")
        if budget:
            requirements["budget"] = budget

        # 添加品牌偏好（合并当前和历史）
        preferred_brands = profile.get("preferred_brands", [])
        if "brand" in entities:
            brand = entities["brand"]
            if brand not in preferred_brands:
                preferred_brands.append(brand)

        if preferred_brands:
            requirements["preferences"] = {"brand": preferred_brands[0]}

        # 添加类别偏好
        preferred_cats = profile.get("preferred_categories", [])
        category = entities.get("category") or (preferred_cats[0] if preferred_cats else None)
        exact_product_name = entities.get("product_name")

        rag_filters = {}
        if category:
            rag_filters["category"] = category
        if budget:
            rag_filters["price_max"] = budget

        # 2. 使用RAG检索相关知识（增强版：包含来源引用和避坑提示）
        rag_result = await self.rag_retriever.retrieve(
            query=message,
            filters=rag_filters or None,
            top_k=10,  # 先召回更多
            search_products=True,
            search_knowledge=True
        )

        # 3. LLM精排（结合用户画像）
        user_context = {
            "skin_type": profile.get("skin_type") or (entities.get("skin_types") or [None])[0],
            "skin_concerns": profile.get("skin_concerns", []) or entities.get("skin_concerns", []),
            "budget": budget,
            "preferred_brands": preferred_brands
        }
        # 移除None值
        user_context = {k: v for k, v in user_context.items() if v is not None}

        rerank_result = await self.rag_retriever.rerank(
            results=rag_result,
            query=message,
            user_context=user_context
        )

        knowledge_context = ""
        if rerank_result.get("knowledge"):
            knowledge_context = "\n".join([
                f"- {k['title']}: {k['content'][:100]}..."
                for k in rerank_result["knowledge"][:2]
            ])

        # 4. 获取商品推荐（使用精排后的结果）
        if rerank_result.get("products"):
            # 使用精排后的商品
            ranked_products = rerank_result["products"][:5]
        else:
            # 回退到原有推荐逻辑
            recommendation = await self.recommendation_service.get_recommendation(
                requirements=requirements,
                category=category,
                budget=budget,
                top_k=3
            )
            ranked_products = recommendation["recommendations"]

        if exact_product_name:
            exact_hits = await execute_query(
                """
                SELECT *
                FROM products
                WHERE name ILIKE $1
                ORDER BY
                    CASE
                        WHEN name = $2 THEN 0
                        WHEN name ILIKE $3 THEN 1
                        ELSE 2
                    END,
                    id DESC
                LIMIT 3
                """,
                f"%{exact_product_name}%",
                exact_product_name,
                f"%{entities.get('product_alias', exact_product_name)}%",
                fetch="all"
            )
            if exact_hits:
                exact_products = [
                    self._format_db_product(
                        product,
                        score=99.0,
                        reason=f"命中明确单品「{entities.get('product_alias', exact_product_name)}」，优先展示该商品。"
                    )
                    for product in exact_hits
                ]
                ranked_products = self._merge_products(exact_products, ranked_products)

        # 5. 更新上下文中的商品记录
        final_recommendation = None
        if ranked_products:
            if not isinstance(context.mentioned_products, list):
                context.mentioned_products = []
            context.mentioned_products.extend(ranked_products)
            # 保存更新后的上下文
            await self.conversation_service.save_context(context)
            final_recommendation = ranked_products[0]

        # 6. 构建决策树（可视化决策过程）
        intent_dict = {
            "intent": intent_result.intent,
            "confidence": intent_result.confidence,
            "category": category,
            "budget": budget,
            "preferences": {"brands": preferred_brands} if preferred_brands else []
        }

        decision_tree = await self.decision_visualizer.analyze_and_build_tree(
            session_id=context.session_id,
            user_query=message,
            intent_result=intent_dict,
            retrieved_products=ranked_products or [],
            final_recommendation=final_recommendation or {}
        )

        # 7. 生成回复（带上下文感知）
        response = await self._generate_recommendation_response(
            message=message,
            requirements=requirements,
            recommendations=ranked_products,
            knowledge=knowledge_context,
            advice=ranked_products[0].get("rerank_reason", "") if ranked_products else "",
            profile_hint=context.get_profile_hint()
        )

        return self._format_response(
            response,
            intent_result,
            products=ranked_products,
            sources=rerank_result.get("knowledge", []),
            citations=rag_result.get("citations", []),  # 增强的来源引用
            pitfalls=rag_result.get("pitfalls", []),    # 避坑提示
            source_type="hybrid_rerank",
            decision_tree=decision_tree.to_dict()
        )

    async def _handle_price_inquiry(
        self,
        intent_result: IntentResult,
        context: ConversationContext
    ) -> Dict[str, Any]:
        """处理价格询问（使用上下文）"""
        entities = intent_result.entities

        # 如果指定了商品，查询该商品价格
        if "products" in entities:
            product_name = entities["products"][0]
            products = await execute_query(
                "SELECT * FROM products WHERE name LIKE $1",
                f"%{product_name}%",
                fetch="all"
            )

            if products:
                p = products[0]
                override = get_product_fact_override(p)
                price_text = (
                    f"{override['price_label']}（{override['price_source']}）"
                    if override.get("price_label")
                    else f"¥{p['price']}"
                )
                response = f"{p['name']} 的参考价格是 {price_text}"
                if p.get("original_price") and float(p["original_price"]) > float(p["price"]):
                    response += f"（原价 ¥{p['original_price']}）"
                response += f"\n\n{p.get('description', '')}"

                return self._format_response(
                    response,
                    intent_result,
                    products=[p],
                    source_type="database"
                )

        # 如果上下文中有最近提到的商品
        elif context.mentioned_products:
            p = context.mentioned_products[-1]
            override = get_product_fact_override(p)
            price_text = (
                f"{override['price_label']}（{override['price_source']}）"
                if override.get("price_label")
                else f"¥{p.get('price', '请咨询客服')}"
            )
            response = f"您刚才问的 {p['name']} 参考价格是 {price_text}"
            return self._format_response(
                response,
                intent_result,
                products=[p],
                source_type="context"
            )

        response = "关于价格，请问您想了解哪款商品？我可以帮您查询。"
        return self._format_response(response, intent_result, source_type="rule")

    async def _handle_rag_query(
        self,
        message: str,
        intent_result: IntentResult,
        context: ConversationContext
    ) -> Dict[str, Any]:
        """
        使用RAG增强的通用问答（带上下文，使用优化的系统Prompt）

        检索知识库 + 商品信息，生成回复
        """
        # 使用RAG检索
        rag_result = await self.rag_retriever.rag_query(message, top_k=5)

        # 如果需要重新生成回复以使用更好的系统提示
        if rag_result.get("response"):
            # 返回增强的RAG结果（包含来源引用和避坑提示）
            return self._format_response(
                rag_result["response"],
                intent_result,
                products=rag_result.get("products", []),
                sources=rag_result.get("knowledge", []),  # 旧格式兼容
                citations=rag_result.get("citations", []),  # 新格式：增强引用
                pitfalls=rag_result.get("pitfalls", []),    # 新格式：避坑提示
                source_type="rag"
            )

        # 如果没有RAG结果，使用系统提示生成通用回复
        profile_hint = build_profile_hint(context.user_profile)
        prompt = f"""用户问题：{message}

{f"用户画像：{profile_hint}" if profile_hint else ""}

请根据你的专业知识回答这个问题。如果涉及商品推荐，请给出具体建议。
如果不知道答案，诚实地说不清楚，不要编造。"""

        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]

        response = await self.llm_service.chat(messages, temperature=0.7)

        return self._format_response(
            response,
            intent_result,
            products=rag_result.get("products", []),
            sources=rag_result.get("knowledge", []),
            citations=rag_result.get("citations", []),
            pitfalls=rag_result.get("pitfalls", []),
            source_type="rag"
        )

    async def _generate_compare_response(
        self,
        comparison: Dict,
        profile_hint: str = ""
    ) -> str:
        """生成对比回复（使用优化的Prompt）"""
        from app.services.prompts import PRODUCT_COMPARE_PROMPT, format_comparison_table

        products = comparison["products"]

        # 构建商品信息表格
        products_table = format_comparison_table(products)

        # 构建用户关注点
        user_focus = profile_hint if profile_hint else "综合对比"

        # 使用优化的对比Prompt
        prompt = PRODUCT_COMPARE_PROMPT.format(
            products_info=products_table,
            user_focus=user_focus
        )

        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]

        try:
            return await self.llm_service.chat(messages, temperature=0.7)
        except Exception as e:
            logger.warning(f"LLM对比生成失败，使用模板回复: {e}")
            # 降级到模板回复
            product_list = "\n".join([
                f"- {p['name']} ({p['brand']}) ¥{p['price']}"
                for p in products
            ])
            summary_text = comparison.get('summary', '各款产品各有特色，具体对比如上')
            profile_text = f"\n\n### 👤 您的偏好\n{profile_hint}" if profile_hint else ""

            return f"""### 📊 商品对比

{product_list}

### 💡 对比分析
{summary_text}{profile_text}

需要我给出具体的购买建议吗？"""

    async def _generate_recommendation_response(
        self,
        message: str,
        requirements: Dict,
        recommendations: List[Dict],
        knowledge: str,
        advice: str,
        profile_hint: str = ""
    ) -> str:
        """生成推荐回复（使用优化的Prompt）"""
        # 使用新的格式化函数
        product_info = "\n".join([
            format_product_info(r)
            for r in recommendations[:3]
        ])

        # 构建用户画像部分
        profile_section = ""
        if profile_hint:
            profile_section = f"\n### 👤 用户画像\n{profile_hint}"

        # 构建知识部分
        knowledge_section = knowledge if knowledge else "暂无相关知识"

        # 使用优化的推荐Prompt
        prompt = SHOPPING_RECOMMEND_PROMPT.format(
            user_request=message,
            profile_section=profile_section,
            product_info=product_info,
            knowledge_section=knowledge_section
        )

        messages = [
            {"role": "system", "content": AGENT_SYSTEM_PROMPT},
            {"role": "user", "content": prompt}
        ]

        response = await self.llm_service.chat(
            messages=messages,
            temperature=0.7
        )
        if "模型服务刚刚有点不稳定" in response or "我刚刚没有稳定连上模型服务" in response:
            return self._build_local_recommendation_fallback(
                message=message,
                recommendations=recommendations,
                knowledge=knowledge
            )
        return response

    def _build_local_recommendation_fallback(
        self,
        message: str,
        recommendations: List[Dict],
        knowledge: str
    ) -> str:
        """外部 LLM 降级时，使用本地检索与排序结果生成可展示答复。"""
        if not recommendations:
            return (
                "我这轮没稳定连上外部模型，但检索链路还在。"
                "你可以继续补充预算、品类、品牌偏好或上传图片，我会继续根据知识库和商品库帮你筛。"
            )

        top = recommendations[0]
        reasons: List[str] = []
        if top.get("rerank_reason"):
            reasons.append(top["rerank_reason"])
        if top.get("brand"):
            reasons.append(f"品牌定位：{top['brand']}，更贴近你当前问到的单品。")
        if top.get("category"):
            reasons.append(f"商品类型：{top['category']}。")
        if knowledge and knowledge != "暂无相关知识":
            first_line = knowledge.split("\n")[0].lstrip("- ").strip()
            if first_line:
                reasons.append(f"知识依据：{first_line}")

        reason_lines = "\n".join(f"- {item}" for item in reasons[:3]) if reasons else "- 已按当前检索结果优先排序。"
        price_text = f"（参考价 ¥{top['price']:.0f}）" if top.get("price") is not None else ""

        return (
            f"### 📌 当前建议\n"
            f"优先看 **{top.get('name', '推荐商品')}** {price_text}。\n\n"
            f"### 💡 为什么是它\n"
            f"{reason_lines}\n\n"
            f"### 🔎 说明\n"
            f"外部模型这轮有波动，但检索、知识库和商品排序都还在正常工作；"
            f"这版回复已经基于你刚才的问题“{message}”和当前命中的资料生成。"
        )

    def _build_no_product_match_reply(
        self,
        message: str,
        category: Optional[str],
        budget: Optional[float],
        knowledge: str
    ) -> str:
        """当商品库没命中真实 SKU 时，返回保守且不编造的答复。"""
        summary_lines = []
        if knowledge and knowledge != "暂无相关知识":
            for raw_line in knowledge.split("\n")[:2]:
                cleaned = raw_line.lstrip("- ").strip()
                if cleaned:
                    summary_lines.append(f"- {cleaned}")

        category_text = category or "当前品类"
        budget_text = f"{int(budget)} 元以内" if budget else "当前预算范围"
        knowledge_block = "\n".join(summary_lines) if summary_lines else "- 先优先看 SPF/PA、防晒剂体系、肤感和是否容易闷痘。"

        return (
            f"### 📌 当前结论\n"
            f"我这轮没有在已核验商品库里命中适合你条件的真实 {category_text} SKU，所以先不给你乱推具体单品。\n\n"
            f"### 💡 先怎么筛\n"
            f"- 预算先卡在 **{budget_text}**。\n"
            f"- 油敏肌通勤更优先看 **轻薄、不闷、好补涂**，而不是一味追求超强防水。\n"
            f"- 如果你容易闷痘，优先避开厚重成膜感太强、上脸明显粘腻的款。\n\n"
            f"### 🔎 本轮可用依据\n"
            f"{knowledge_block}\n\n"
            f"### 🎯 下一步建议\n"
            f"你可以直接发 2-3 个候选商品名、商品图或成分表给我，我会继续按真实商品逐个帮你筛。"
        )

    def _format_response(
        self,
        response: str,
        intent_result: IntentResult,
        products: Optional[List[Dict]] = None,
        sources: Optional[List[Dict]] = None,
        comparison_data: Optional[Dict] = None,
        source_type: str = "agent",
        decision_tree: Optional[Dict] = None,
        citations: Optional[List[Dict]] = None,
        pitfalls: Optional[List[Dict]] = None
    ) -> Dict[str, Any]:
        """格式化响应结果（增强版：包含来源引用和避坑提示）"""
        result = {
            "response": response,
            "intent": {
                "type": intent_result.intent,
                "confidence": intent_result.confidence,
                "entities": intent_result.entities
            },
            "products": products or [],
            "sources": sources or [],  # 旧格式，保留兼容
            "citations": citations or [],  # 新格式：增强的来源引用
            "pitfalls": pitfalls or [],    # 新格式：避坑提示
            "comparison_data": comparison_data,
            "metadata": {
                "source_type": source_type,
                "timestamp": datetime.now().isoformat(),
                "has_citations": bool(citations),
                "has_pitfalls": bool(pitfalls)
            }
        }

        # 添加决策树数据（如果存在）
        if decision_tree:
            result["decision_process"] = decision_tree

        return result


# ==================== 全局实例 ====================

_agent: Optional[ShoppingAgent] = None


def get_shopping_agent() -> ShoppingAgent:
    """获取智能导购Agent实例"""
    global _agent
    if _agent is None:
        _agent = ShoppingAgent()
    return _agent
