"""
护肤产品数据填充脚本

添加专业护肤产品数据，包含：
- 成分信息
- 适用肤质
- 功效认证
- 专业评分
"""

import asyncio
from app.database.postgres import execute_query, init_postgres_pool

# 护肤产品数据
SKINCARE_PRODUCTS = [
    # 精华液
    {
        "name": "兰蔻小黑瓶精华",
        "brand": "兰蔻",
        "category": "护肤-精华",
        "price": 1080,
        "description": "第二代小黑瓶精华，专为抵御初老设计。含独家专利 Binary Complex，深入修护肌肤屏障，改善细纹暗沉。质地清爽不黏腻，适合各种肤质。",
        "specs": {
            "容量": "50ml",
            "质地": "清爽精华液",
            "成分": "二裂酵母发酵产物溶胞物、透明质酸钠、维生素E",
            "适用": "各种肤质",
            "功效": "抗初老、修护、保湿",
            "保质期": "3年"
        },
        "tags": ["抗老", "修护", "经典", "明星产品"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "二裂酵母", "percentage": "10%", "effect": "修护屏障"},
                {"name": "透明质酸", "percentage": "1%", "effect": "深层保湿"}
            ],
            "skin_types": ["干性", "油性", "混合性", "敏感性"],
            "concerns": ["初老", "暗沉", "细纹", "干燥"],
            "professional_rating": 4.7,
            "user_rating": 4.8
        },
        "stock": 80
    },
    {
        "name": "雅诗兰黛小棕瓶精华",
        "brand": "雅诗兰黛",
        "category": "护肤-精华",
        "price": 960,
        "description": "特润修护肌活精华露，含细胞修护复合物，夜间修护肌肤。8倍抗氧化能力，改善细纹、松弛、暗沉等问题。经典棕瓶，夜间修护首选。",
        "specs": {
            "容量": "30ml",
            "质地": "滋润精华液",
            "成分": "二裂酵母发酵产物溶胞物、咖啡因、红没药醇",
            "适用": "各种肤质",
            "功效": "夜间修护、抗老、抗氧化",
            "保质期": "3年"
        },
        "tags": ["抗老", "夜间修护", "经典", "明星产品"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "二裂酵母", "percentage": "15%", "effect": "修护抗老"},
                {"name": "红没药醇", "percentage": "0.5%", "effect": "舒缓"}
            ],
            "skin_types": ["干性", "混合性", "中性"],
            "concerns": ["细纹", "松弛", "暗沉", "干燥"],
            "professional_rating": 4.8,
            "user_rating": 4.7
        },
        "stock": 75
    },
    {
        "name": "SK-II神仙水",
        "brand": "SK-II",
        "category": "护肤-精华水",
        "price": 1690,
        "description": "含有90%以上PITERA™成分的精华水，改善肌肤代谢，让肌肤水嫩透亮。日本进口，经典护肤水，适合追求肌肤质感的女性。",
        "specs": {
            "容量": "230ml",
            "质地": "清爽水状",
            "成分": "PITERA™、水、丁二醇",
            "适用": "各种肤质",
            "功效": "改善肤质、提亮、保湿",
            "保质期": "3年"
        },
        "tags": ["提亮", "改善肤质", "高端", "经典"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "PITERA™", "percentage": "90%", "effect": "改善代谢"}
            ],
            "skin_types": ["油性", "混合性", "中性"],
            "concerns": ["粗糙", "暗沉", "出油", "毛孔粗大"],
            "professional_rating": 4.6,
            "user_rating": 4.5
        },
        "stock": 60
    },

    # 面霜
    {
        "name": "科颜氏高保湿面霜",
        "brand": "科颜氏",
        "category": "护肤-面霜",
        "price": 580,
        "description": "经典保湿面霜，含角鲨烷和冰川保护蛋白，24小时深层保湿。质地丰润不油腻，适合干性及混合性肌肤在秋冬使用。",
        "specs": {
            "容量": "50ml",
            "质地": "丰润面霜",
            "成分": "角鲨烷、冰川保护蛋白、甘油",
            "适用": "干性、混合性",
            "功效": "深层保湿、修护屏障",
            "保质期": "3年"
        },
        "tags": ["保湿", "修护", "秋冬", "高性价比"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "角鲨烷", "percentage": "5%", "effect": "修护屏障"},
                {"name": "冰川保护蛋白", "percentage": "2%", "effect": "保湿"}
            ],
            "skin_types": ["干性", "混合性"],
            "concerns": ["干燥", "起皮", "敏感", "粗糙"],
            "professional_rating": 4.5,
            "user_rating": 4.6
        },
        "stock": 120
    },
    {
        "name": "海蓝之谜面霜",
        "brand": "海蓝之谜",
        "category": "护肤-面霜",
        "price": 2680,
        "description": "神奇面霜，含深海巨藻精华，修护受损肌肤。经典保湿面霜，适合各种肌肤类型，尤其是干燥和敏感肌肤。",
        "specs": {
            "容量": "30ml",
            "质地": "丰润面霜",
            "成分": "深海巨藻精华、矿物油、角鲨烷",
            "适用": "各种肤质",
            "功效": "深层修护、保湿、抗老",
            "保质期": "3年"
        },
        "tags": ["修护", "保湿", "高端", "经典"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "深海巨藻", "percentage": "保密", "effect": "修护抗老"}
            ],
            "skin_types": ["干性", "敏感性", "混合性"],
            "concerns": ["干燥", "敏感", "初老", "粗糙"],
            "professional_rating": 4.9,
            "user_rating": 4.7
        },
        "stock": 40
    },

    # 防晒
    {
        "name": "安热沙金瓶防晒",
        "brand": "安热沙",
        "category": "护肤-防晒",
        "price": 380,
        "description": "资生堂旗下专业防晒品牌，SPF50+ PA++++，超强防晒力。遇水更强技术，海边户外都适用。质地清爽不泛白。",
        "specs": {
            "容量": "60ml",
            "质地": "清爽乳液",
            "成分": "氧化锌、甲氧基肉桂酸乙基己酯",
            "SPF": "SPF50+",
            "PA": "PA++++",
            "防水": "是"
        },
        "tags": ["防晒", "防水", "户外", "经典"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "氧化锌", "percentage": "保密", "effect": "物理防晒"}
            ],
            "skin_types": ["油性", "混合性", "中性"],
            "concerns": ["防晒", "出油", "毛孔堵塞"],
            "professional_rating": 4.7,
            "user_rating": 4.8
        },
        "stock": 200
    },
    {
        "name": "兰蔻空气感防晒",
        "brand": "兰蔻",
        "category": "护肤-防晒",
        "price": 520,
        "description": "空气感防晒乳，SPF50 PA++++，轻盈质地不油腻。含Mexoryl XL防晒成分，全波段防护。适合日常使用，可作为妆前打底。",
        "specs": {
            "容量": "50ml",
            "质地": "轻薄乳液",
            "成分": "Mexoryl XL、Mexoryl SX、二氧化钛",
            "SPF": "SPF50",
            "PA": "PA++++",
            "防水": "否"
        },
        "tags": ["防晒", "轻薄", "日常", "妆前打底"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "Mexoryl XL", "percentage": "保密", "effect": "全波段防护"}
            ],
            "skin_types": ["油性", "混合性", "中性"],
            "concerns": ["防晒", "油腻", "暗沉"],
            "professional_rating": 4.6,
            "user_rating": 4.5
        },
        "stock": 150
    },

    # 眼霜
    {
        "name": "雅诗兰黛小棕瓶眼霜",
        "brand": "雅诗兰黛",
        "category": "护肤-眼霜",
        "price": 680,
        "description": "特润修护精华眼霜，改善眼周细纹、黑眼圈、浮肿。含二裂酵母发酵产物，温和不刺激。凝胶质地，吸收快速。",
        "specs": {
            "容量": "15ml",
            "质地": "凝胶面霜",
            "成分": "二裂酵母发酵产物溶胞物、咖啡因",
            "适用": "各种肤质",
            "功效": "淡化细纹、改善黑眼圈",
            "保质期": "3年"
        },
        "tags": ["眼霜", "抗老", "修护", "经典"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "二裂酵母", "percentage": "10%", "effect": "修护抗老"},
                {"name": "咖啡因", "percentage": "1%", "effect": "消肿"}
            ],
            "skin_types": ["干性", "油性", "混合性"],
            "concerns": ["细纹", "黑眼圈", "浮肿", "干燥"],
            "professional_rating": 4.7,
            "user_rating": 4.6
        },
        "stock": 90
    },

    # 爽肤水
    {
        "name": "悦木之源菌菇水",
        "brand": "悦木之源",
        "category": "护肤-爽肤水",
        "price": 320,
        "description": "灵芝发酵精华爽肤水，调理水油平衡。适合油性、混合性肌肤，改善痘痘、闭口问题。温和不刺激，可湿敷。",
        "specs": {
            "容量": "200ml",
            "质地": "清爽水状",
            "成分": "灵芝发酵精华、白桦茸提取物",
            "适用": "油性、混合性、痘痘肌",
            "功效": "调理水油、祛痘、舒缓",
            "保质期": "3年"
        },
        "tags": ["调理", "祛痘", "舒缓", "高性价比"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "灵芝发酵", "percentage": "保密", "effect": "调理修护"}
            ],
            "skin_types": ["油性", "混合性", "痘痘肌"],
            "concerns": ["出油", "痘痘", "闭口", "毛孔粗大"],
            "professional_rating": 4.4,
            "user_rating": 4.5
        },
        "stock": 180
    },
    {
        "name": "科颜氏金盏花爽肤水",
        "brand": "科颜氏",
        "category": "护肤-爽肤水",
        "price": 380,
        "description": "金盏花提取植物精华爽肤水，调理油脂、收敛毛孔。适合油性、痘痘肌肤，温和无酒精。经典爽肤水，多年畅销。",
        "specs": {
            "容量": "250ml",
            "质地": "清爽水状",
            "成分": "金盏花提取物、牛蒡根提取物",
            "适用": "油性、痘痘肌",
            "功效": "控油、收敛毛孔、舒缓",
            "保质期": "3年"
        },
        "tags": ["控油", "收敛毛孔", "经典", "无酒精"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "金盏花", "percentage": "保密", "effect": "控油舒缓"}
            ],
            "skin_types": ["油性", "痘痘肌", "混合性"],
            "concerns": ["出油", "毛孔粗大", "痘痘", "油光"],
            "professional_rating": 4.5,
            "user_rating": 4.4
        },
        "stock": 160
    },

    # 卸妆
    {
        "name": "植村秀琥珀卸妆油",
        "brand": "植村秀",
        "category": "护肤-卸妆",
        "price": 480,
        "description": "经典琥珀卸妆油，深层清洁毛孔污垢。遇水乳化快速，卸妆干净不残留。适合各种肤质，温和不刺激。",
        "specs": {
            "容量": "150ml",
            "质地": "油状",
            "成分": "矿物油、橄榄油、霍霍巴油",
            "适用": "各种肤质",
            "功效": "深层清洁、卸妆",
            "保质期": "3年"
        },
        "tags": ["卸妆", "深层清洁", "经典", "温和"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "橄榄油", "percentage": "保密", "effect": "温和卸妆"}
            ],
            "skin_types": ["干性", "油性", "混合性"],
            "concerns": ["卸妆", "毛孔清洁", "残留粉底"],
            "professional_rating": 4.8,
            "user_rating": 4.7
        },
        "stock": 100
    },
    {
        "name": "贝德玛粉水",
        "brand": "贝德玛",
        "category": "护肤-卸妆",
        "price": 188,
        "description": "舒缓多效洁肤液，温和卸妆同时舒缓肌肤。适合敏感肌，无需水洗。粉色瓶款适合干性及敏感性肌肤。",
        "specs": {
            "容量": "500ml",
            "质地": "清爽水状",
            "成分": "胶体燕麦粒、黄瓜提取物",
            "适用": "干性、敏感性",
            "功效": "温和卸妆、舒缓",
            "保质期": "3年"
        },
        "tags": ["卸妆", "温和", "敏感肌", "高性价比"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "胶体燕麦", "percentage": "保密", "effect": "舒缓保湿"}
            ],
            "skin_types": ["干性", "敏感性"],
            "concerns": ["敏感", "干燥", "温和卸妆"],
            "professional_rating": 4.6,
            "user_rating": 4.7
        },
        "stock": 220
    },
]

# 轻扩展美妆产品数据
BEAUTY_PRODUCTS = [
    {
        "name": "阿玛尼权力粉底液",
        "brand": "阿玛尼",
        "category": "美妆-粉底",
        "price": 680,
        "description": "高持妆粉底液，妆感细腻柔雾，兼顾遮瑕与轻薄。适合混油皮、通勤底妆和在意持妆稳定度的人群。",
        "specs": {
            "容量": "30ml",
            "妆效": "柔雾偏自然",
            "遮瑕": "中高",
            "适用": "混油性、油性、中性",
            "功效": "均匀肤色、持妆、柔焦",
            "保质期": "3年"
        },
        "tags": ["底妆", "持妆", "柔雾", "通勤"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "甘油", "percentage": "保密", "effect": "减少卡粉"},
                {"name": "柔焦粉体", "percentage": "保密", "effect": "平滑毛孔"}
            ],
            "skin_types": ["混合性", "油性", "中性"],
            "concerns": ["持妆", "暗沉", "毛孔修饰", "均匀肤色"],
            "finish": "柔雾",
            "professional_rating": 4.7,
            "user_rating": 4.6
        },
        "stock": 90
    },
    {
        "name": "雅诗兰黛DW持妆粉底液",
        "brand": "雅诗兰黛",
        "category": "美妆-粉底",
        "price": 520,
        "description": "经典持妆粉底液，遮瑕力强，适合追求无暇妆感和长时间不脱妆的人群。更适合偏油或混合肤质。",
        "specs": {
            "容量": "30ml",
            "妆效": "半哑光",
            "遮瑕": "高",
            "适用": "油性、混合性",
            "功效": "高遮瑕、长效持妆、控油",
            "保质期": "3年"
        },
        "tags": ["底妆", "高遮瑕", "持妆", "经典"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "成膜剂", "percentage": "保密", "effect": "增强持妆"},
                {"name": "吸油粉体", "percentage": "保密", "effect": "控油柔焦"}
            ],
            "skin_types": ["油性", "混合性"],
            "concerns": ["遮瑕", "出油", "脱妆", "痘印修饰"],
            "finish": "半哑光",
            "professional_rating": 4.8,
            "user_rating": 4.7
        },
        "stock": 110
    },
    {
        "name": "NARS裸光蜜粉饼",
        "brand": "NARS",
        "category": "美妆-散粉",
        "price": 400,
        "description": "透明蜜粉饼，主打定妆和柔焦，不明显改变底妆颜色。适合用来压T区、减少油光并维持妆面干净度。",
        "specs": {
            "净含量": "10g",
            "妆效": "柔焦自然",
            "适用": "混合性、油性、中性",
            "功效": "定妆、控油、减少毛孔感",
            "保质期": "3年"
        },
        "tags": ["定妆", "控油", "柔焦", "补妆"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "云母", "percentage": "保密", "effect": "柔焦提亮"},
                {"name": "硅石", "percentage": "保密", "effect": "吸附油脂"}
            ],
            "skin_types": ["混合性", "油性", "中性"],
            "concerns": ["出油", "脱妆", "毛孔修饰"],
            "finish": "轻雾感",
            "professional_rating": 4.6,
            "user_rating": 4.7
        },
        "stock": 140
    },
    {
        "name": "CPB钻光气垫",
        "brand": "CPB",
        "category": "美妆-气垫",
        "price": 850,
        "description": "光泽感气垫，妆面细腻通透，适合想要精致奶油肌妆效的人群。对干皮和中性皮更友好。",
        "specs": {
            "净含量": "15g",
            "妆效": "奶油光泽肌",
            "遮瑕": "中等",
            "适用": "干性、中性、混合性",
            "功效": "提亮肤色、修饰瑕疵、提升精致度",
            "保质期": "3年"
        },
        "tags": ["气垫", "光泽", "奶油肌", "精致妆感"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "保湿复配", "percentage": "保密", "effect": "减少起皮卡纹"}
            ],
            "skin_types": ["干性", "中性", "混合性"],
            "concerns": ["暗沉", "粗糙", "底妆不服帖"],
            "finish": "光泽",
            "professional_rating": 4.6,
            "user_rating": 4.5
        },
        "stock": 60
    },
    {
        "name": "植村秀小方瓶妆前乳",
        "brand": "植村秀",
        "category": "美妆-妆前",
        "price": 390,
        "description": "轻薄妆前乳，帮助后续底妆更贴肤、更稳定，适合容易卡粉或底妆容易斑驳的人群。",
        "specs": {
            "容量": "30ml",
            "妆效": "平滑贴肤",
            "适用": "干性、混合性、中性",
            "功效": "服帖底妆、柔润肤感、减少卡粉",
            "保质期": "3年"
        },
        "tags": ["妆前", "服帖", "底妆打底", "细腻"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "硅弹体", "percentage": "保密", "effect": "平滑肌理"},
                {"name": "保湿剂", "percentage": "保密", "effect": "减少起皮"}
            ],
            "skin_types": ["干性", "混合性", "中性"],
            "concerns": ["卡粉", "浮粉", "底妆斑驳"],
            "finish": "柔润",
            "professional_rating": 4.5,
            "user_rating": 4.5
        },
        "stock": 130
    },
    {
        "name": "YSL小金条细管口红",
        "brand": "YSL",
        "category": "美妆-口红",
        "price": 380,
        "description": "哑光细管口红，显色度高，适合通勤和正式场合。更适合追求高级感妆容和精致气质的人群。",
        "specs": {
            "净含量": "2.2g",
            "妆效": "高级柔雾",
            "适用": "日常通勤、正式妆容",
            "功效": "提气色、提升妆容完整度",
            "保质期": "3年"
        },
        "tags": ["口红", "显气色", "柔雾", "通勤"],
        "skincare_info": {
            "key_ingredients": [
                {"name": "合成蜡", "percentage": "保密", "effect": "提升成膜与显色"}
            ],
            "skin_types": ["各种肤质"],
            "concerns": ["气色不足", "妆容完整度", "正式场合妆感"],
            "finish": "柔雾",
            "professional_rating": 4.5,
            "user_rating": 4.6
        },
        "stock": 150
    }
]

# 护肤知识库文档
SKINCARE_KNOWLEDGE = [
    {
        "title": "护肤步骤顺序",
        "content": "正确的护肤步骤是：卸妆→洁面→爽肤水→精华→眼霜→面霜→防晒。早晚步骤略有不同，早上可省去卸妆环节。",
        "category": "护肤基础",
        "keywords": ["护肤步骤", "顺序", "基础"]
    },
    {
        "title": "如何选择精华液",
        "content": "选择精华液时，首先要明确自己的护肤需求：抗老选含A醇、二裂酵母的产品；美白选含VC、烟酰胺的产品；保湿选含玻尿酸、神经酰胺的产品。",
        "category": "产品选择",
        "keywords": ["精华", "选择", "攻略"]
    },
    {
        "title": "肤质判断方法",
        "content": "干性肌肤：洗完脸后紧绷感明显；油性肌肤：T区出油明显，毛孔粗大；混合性肌肤：T区油、两颊干；敏感性肌肤：容易泛红刺痛。根据肤质选择产品很重要。",
        "category": "肤质分析",
        "keywords": ["肤质", "判断", "测试"]
    },
    {
        "title": "防晒的重要性",
        "content": "紫外线是皮肤老化的主要原因，80%的皱纹源于光老化。建议每天使用SPF30以上的防晒产品，户外活动选择SPF50+的产品。",
        "category": "防晒",
        "keywords": ["防晒", "光老化", "护肤"]
    },
    {
        "title": "常见护肤成分解析",
        "content": "烟酰胺：美白提亮、控油；玻尿酸：深层保湿；A醇：抗老、改善细纹；水杨酸：去角质、改善痘痘；神经酰胺：修护屏障。",
        "category": "成分知识",
        "keywords": ["成分", "烟酰胺", "玻尿酸", "A醇"]
    },
    {
        "title": "敏感肌护肤建议",
        "content": "敏感肌要避免酒精、香精、防腐剂等刺激性成分。选择温和的氨基酸洁面，避免磨砂产品，护肤步骤从简，注重修护屏障。",
        "category": "敏感肌",
        "keywords": ["敏感肌", "护肤", "建议"]
    },
]

BEAUTY_KNOWLEDGE = [
    {
        "title": "底妆怎么按肤质选",
        "content": "油皮和混油皮更适合持妆控油型底妆，避免太厚重的高保湿底妆；干皮更适合带润泽感的粉底或气垫，妆前保湿要做足；敏感肌优先选配方简单、香精酒精负担较低的底妆。",
        "category": "美妆-底妆",
        "keywords": ["底妆", "粉底", "气垫", "肤质", "持妆"]
    },
    {
        "title": "成分表里要留意什么",
        "content": "看成分表时，先关注是否含高浓度酒精、香精、精油或容易刺激的酸类；再看是否有保湿剂、柔润剂和成膜剂来支撑肤感与持妆。敏感肌和屏障不稳时，不建议同时叠加太多强功效产品。",
        "category": "成分知识",
        "keywords": ["成分表", "刺激", "酒精", "香精", "持妆"]
    },
    {
        "title": "妆前、防晒、底妆怎么搭配",
        "content": "防晒和底妆都容易搓泥时，通常是前一层没成膜、叠加太快，或者质地冲突。建议护肤后留出成膜时间，再上防晒，最后按需加妆前和底妆。干皮优先保湿型搭配，油皮优先轻薄控油型搭配。",
        "category": "美妆-搭配",
        "keywords": ["妆前", "防晒", "底妆", "搓泥", "搭配"]
    },
]


async def add_skincare_products():
    """添加护肤产品到数据库"""
    await init_postgres_pool()

    print("=== 开始添加护肤产品数据 ===\n")

    # 检查是否需要添加skincare_info列
    try:
        await execute_query("""
            ALTER TABLE products ADD COLUMN IF NOT EXISTS skincare_info JSONB
        """)
        print("✅ 添加skincare_info字段")
    except Exception as e:
        print(f"⚠️  添加字段跳过: {e}")

    added_count = 0
    skipped_count = 0

    for product in SKINCARE_PRODUCTS:
        try:
            # 检查是否已存在
            existing = await execute_query(
                "SELECT id FROM products WHERE name = $1",
                product["name"],
                fetch="one"
            )

            if existing:
                print(f"⏭️  跳过已存在: {product['name']}")
                skipped_count += 1
                continue

            # 插入商品
            import json
            await execute_query(
                """INSERT INTO products (name, brand, category, price, description, specs, tags, stock, skincare_info, created_at)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW())""",
                product["name"],
                product["brand"],
                product["category"],
                product["price"],
                product["description"],
                json.dumps(product["specs"], ensure_ascii=False),
                product["tags"],
                product["stock"],
                json.dumps(product["skincare_info"], ensure_ascii=False),
                fetch="none"
            )

            print(f"✅ 添加成功: {product['name']} - ¥{product['price']}")
            added_count += 1

        except Exception as e:
            print(f"❌ 添加失败: {product['name']} - {e}")

    print(f"\n=== 完成 ===")
    print(f"新增: {added_count} 条")
    print(f"跳过: {skipped_count} 条")


async def add_skincare_knowledge():
    """添加护肤知识库"""
    await init_postgres_pool()

    print("\n=== 开始添加护肤知识库 ===\n")

    added_count = 0

    for knowledge in SKINCARE_KNOWLEDGE:
        try:
            await execute_query(
                """INSERT INTO knowledge_base (title, content, category, keywords, created_at)
                   VALUES ($1, $2, $3, $4, NOW())""",
                knowledge["title"],
                knowledge["content"],
                knowledge["category"],
                knowledge["keywords"],
                fetch="none"
            )

            print(f"✅ 添加知识: {knowledge['title']}")
            added_count += 1

        except Exception as e:
            print(f"❌ 添加失败: {knowledge['title']} - {e}")

    print(f"\n=== 知识库完成，新增 {added_count} 条 ===")


async def add_beauty_products():
    """添加轻扩展美妆产品到数据库"""
    await init_postgres_pool()

    print("\n=== 开始添加美妆产品数据 ===\n")

    added_count = 0
    skipped_count = 0

    for product in BEAUTY_PRODUCTS:
        try:
            existing = await execute_query(
                "SELECT id FROM products WHERE name = $1",
                product["name"],
                fetch="one"
            )

            if existing:
                print(f"⏭️  跳过已存在: {product['name']}")
                skipped_count += 1
                continue

            import json
            await execute_query(
                """INSERT INTO products (name, brand, category, price, description, specs, tags, stock, skincare_info, created_at)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, NOW())""",
                product["name"],
                product["brand"],
                product["category"],
                product["price"],
                product["description"],
                json.dumps(product["specs"], ensure_ascii=False),
                product["tags"],
                product["stock"],
                json.dumps(product["skincare_info"], ensure_ascii=False),
                fetch="none"
            )

            print(f"✅ 添加成功: {product['name']} - ¥{product['price']}")
            added_count += 1
        except Exception as e:
            print(f"❌ 添加失败: {product['name']} - {e}")

    print(f"\n=== 美妆产品完成 ===")
    print(f"新增: {added_count} 条")
    print(f"跳过: {skipped_count} 条")


async def add_beauty_knowledge():
    """添加轻扩展美妆知识库"""
    await init_postgres_pool()

    print("\n=== 开始添加美妆知识库 ===\n")

    added_count = 0

    for knowledge in BEAUTY_KNOWLEDGE:
        try:
            await execute_query(
                """INSERT INTO knowledge_base (title, content, category, keywords, created_at)
                   VALUES ($1, $2, $3, $4, NOW())""",
                knowledge["title"],
                knowledge["content"],
                knowledge["category"],
                knowledge["keywords"],
                fetch="none"
            )

            print(f"✅ 添加知识: {knowledge['title']}")
            added_count += 1
        except Exception as e:
            print(f"❌ 添加失败: {knowledge['title']} - {e}")

    print(f"\n=== 美妆知识库完成，新增 {added_count} 条 ===")


if __name__ == "__main__":
    asyncio.run(add_skincare_products())
    asyncio.run(add_skincare_knowledge())
    asyncio.run(add_beauty_products())
    asyncio.run(add_beauty_knowledge())
