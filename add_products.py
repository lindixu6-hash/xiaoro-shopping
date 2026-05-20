"""
商品数据填充脚本

为数据库添加更多测试商品数据
"""

import asyncio
from app.database.postgres import execute_query, init_postgres_pool

# 更多商品数据
PRODUCTS = [
    # 手机类
    {
        "name": "iPhone 15 Pro Max",
        "brand": "苹果",
        "category": "手机",
        "price": 9999,
        "description": "A17 Pro芯片，钛金属边框，4800万像素主摄，6.7英寸超视网膜XDR显示屏，支持Action Button。",
        "specs": {"处理器": "A17 Pro", "屏幕": "6.7英寸OLED", "电池": "4422mAh", "拍照": "4800万三摄"},
        "tags": ["旗舰", "拍照", "5G", "苹果"],
        "stock": 50
    },
    {
        "name": "小米14 Ultra",
        "brand": "小米",
        "category": "手机",
        "price": 5999,
        "description": "骁龙8 Gen 3处理器，徕卡光学镜头，2K曲面屏，120W快充，卫星通信。",
        "specs": {"处理器": "骁龙8 Gen 3", "屏幕": "6.73英寸2K", "电池": "5000mAh", "拍照": "5000万四摄"},
        "tags": ["旗舰", "徕卡", "快充", "5G"],
        "stock": 80
    },
    {
        "name": "华为P60 Art",
        "brand": "华为",
        "category": "手机",
        "price": 7988,
        "description": "麒麟9000S芯片，超光变XMAGE影像，昆仑玻璃，6.67英寸OLED曲面屏。",
        "specs": {"处理器": "麒麟9000S", "屏幕": "6.67英寸OLED", "电池": "4815mAh", "拍照": "4800万三摄"},
        "tags": ["旗舰", "拍照", "5G", "华为"],
        "stock": 60
    },
    {
        "name": "Redmi K70 Pro",
        "brand": "小米",
        "category": "手机",
        "price": 3299,
        "description": "骁龙8 Gen 2处理器，2K高光屏，120W快充，5000万像素OIS光学防抖。",
        "specs": {"处理器": "骁龙8 Gen 2", "屏幕": "6.67英寸2K", "电池": "5000mAh", "拍照": "5000万双摄"},
        "tags": ["性价比", "游戏", "5G"],
        "stock": 120
    },
    {
        "name": "vivo X100 Pro",
        "brand": "vivo",
        "category": "手机",
        "price": 5499,
        "description": "天玑9300处理器，蔡司APO超级长焦，蓝海电池，IP68防水。",
        "specs": {"处理器": "天玑9300", "屏幕": "6.78英寸OLED", "电池": "5400mAh", "拍照": "5000万三摄"},
        "tags": ["旗舰", "拍照", "蔡司", "5G"],
        "stock": 70
    },
    {
        "name": "OPPO Find X7 Ultra",
        "brand": "OPPO",
        "category": "手机",
        "price": 5999,
        "description": "骁龙8 Gen 3处理器，哈苏影像系统，2K钻石屏，100W快充。",
        "specs": {"处理器": "骁龙8 Gen 3", "屏幕": "6.82英寸2K", "电池": "5000mAh", "拍照": "5000万四摄"},
        "tags": ["旗舰", "拍照", "哈苏", "5G"],
        "stock": 65
    },

    # 笔记本电脑
    {
        "name": "MacBook Pro 14英寸 M3 Pro",
        "brand": "苹果",
        "category": "笔记本电脑",
        "price": 14999,
        "description": "M3 Pro芯片，11核CPU，14核GPU，18GB统一内存，512GB SSD，Liquid Retina XDR显示屏。",
        "specs": {"处理器": "M3 Pro", "内存": "18GB", "存储": "512GB", "屏幕": "14.2英寸Liquid Retina XDR"},
        "tags": ["专业", "轻薄", "苹果", "创意"],
        "stock": 30
    },
    {
        "name": "联想ThinkPad X1 Carbon",
        "brand": "联想",
        "category": "笔记本电脑",
        "price": 12999,
        "description": "Intel Core i7，16GB内存，1TB SSD，14英寸2.8K OLED屏，商务本标杆。",
        "specs": {"处理器": "Intel i7", "内存": "16GB", "存储": "1TB", "屏幕": "14英寸2.8K OLED"},
        "tags": ["商务", "轻薄", "ThinkPad"],
        "stock": 45
    },
    {
        "name": "华硕ROG玩家国度幻16",
        "brand": "华硕",
        "category": "笔记本电脑",
        "price": 8999,
        "description": "AMD Ryzen 9，16GB内存，1TB SSD，16英寸星云屏，RTX4060显卡，游戏本。",
        "specs": {"处理器": "AMD Ryzen 9", "内存": "16GB", "存储": "1TB", "屏幕": "16英寸2.5K", "显卡": "RTX4060"},
        "tags": ["游戏", "性能", "ROG"],
        "stock": 55
    },

    # 耳机
    {
        "name": "AirPods Pro 2",
        "brand": "苹果",
        "category": "耳机",
        "price": 1899,
        "description": "主动降噪，通透模式，空间音频，MagSafe充电盒，USB-C接口。",
        "specs": {"降噪": "主动降噪", "续航": "6小时+24小时", "防水": "IPX4"},
        "tags": ["降噪", "苹果", "无线"],
        "stock": 200
    },
    {
        "name": "索尼WH-1000XM5",
        "brand": "索尼",
        "category": "耳机",
        "price": 2299,
        "description": "业界领先降噪，30小时续航，舒适佩戴，Hi-Res音质认证。",
        "specs": {"降噪": "主动降噪", "续航": "30小时", "蓝牙": "5.2"},
        "tags": ["降噪", "Hi-Res", "头戴式"],
        "stock": 150
    },
    {
        "name": "Bose QuietComfort Ultra",
        "brand": "Bose",
        "category": "耳机",
        "price": 1999,
        "description": "CustomTune技术，沉浸式音频，24小时续航，超舒适佩戴。",
        "specs": {"降噪": "自适应降噪", "续航": "24小时", "蓝牙": "5.3"},
        "tags": ["降噪", "舒适", "头戴式"],
        "stock": 120
    },
    {
        "name": "小米Buds 4 Pro",
        "brand": "小米",
        "category": "耳机",
        "price": 699,
        "description": "48dB深度降噪，Hi-Res音质，IP54防水，33小时总续航。",
        "specs": {"降噪": "48dB降噪", "续航": "9小时+24小时", "防水": "IP54"},
        "tags": ["降噪", "性价比", "无线"],
        "stock": 300
    },

    # 智能手表
    {
        "name": "Apple Watch Series 9",
        "brand": "苹果",
        "category": "智能手表",
        "price": 2999,
        "description": "S9 SiP芯片，全天候视网膜显示屏，健康监测，ECG心电图。",
        "specs": {"屏幕": "视网膜显示屏", "防水": "50米", "传感器": "血氧、ECG、体温"},
        "tags": ["健康", "苹果", "防水"],
        "stock": 100
    },
    {
        "name": "华为Watch GT 4",
        "brand": "华为",
        "category": "智能手表",
        "price": 1488,
        "description": "14天超长续航，TruSeen 5.5心率监测，100+运动模式。",
        "specs": {"屏幕": "AMOLED", "续航": "14天", "防水": "50米"},
        "tags": ["长续航", "运动", "华为"],
        "stock": 180
    },
    {
        "name": "小米手表S3",
        "brand": "小米",
        "category": "智能手表",
        "price": 799,
        "description": "eSIM独立通话，116种运动模式，5ATM防水，蓝牙通话。",
        "specs": {"屏幕": "1.43英寸AMOLED", "续航": "7天", "防水": "5ATM"},
        "tags": ["eSIM", "运动", "性价比"],
        "stock": 250
    },

    # 平板
    {
        "name": "iPad Pro 12.9英寸 M2",
        "brand": "苹果",
        "category": "平板",
        "price": 8499,
        "description": "M2芯片，Liquid Retina XDR显示屏，120Hz ProMotion，支持Apple Pencil Pro。",
        "specs": {"处理器": "M2", "屏幕": "12.9英寸Liquid Retina XDR", "存储": "128GB起步"},
        "tags": ["专业", "创作", "苹果"],
        "stock": 60
    },
    {
        "name": "小米平板6 Max",
        "brand": "小米",
        "category": "平板",
        "price": 3599,
        "description": "14英寸超大屏，骁龙8+ Gen 1，33W快充，八扬声器。",
        "specs": {"处理器": "骁龙8+ Gen 1", "屏幕": "14英寸2.8K", "电池": "10000mAh"},
        "tags": ["大屏", "影音", "性价比"],
        "stock": 90
    },
    {
        "name": "华为MatePad Pro 13.2",
        "brand": "华为",
        "category": "平板",
        "price": 5199,
        "description": "麒麟9000S，13.2英寸OLED大屏，星闪技术，PC级应用。",
        "specs": {"处理器": "麒麟9000S", "屏幕": "13.2英寸OLED", "电池": "10100mAh"},
        "tags": ["大屏", "办公", "华为"],
        "stock": 75
    },
]


async def add_products():
    """添加商品数据到数据库"""
    await init_postgres_pool()

    print("=== 开始添加商品数据 ===\n")

    added_count = 0
    skipped_count = 0

    for product in PRODUCTS:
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
                """INSERT INTO products (name, brand, category, price, description, specs, tags, stock, created_at)
                   VALUES ($1, $2, $3, $4, $5, $6, $7, $8, NOW())""",
                product["name"],
                product["brand"],
                product["category"],
                product["price"],
                product["description"],
                json.dumps(product["specs"], ensure_ascii=False),  # 转为JSON字符串
                product["tags"],  # PostgreSQL会自动处理数组类型
                product["stock"],
                fetch="none"
            )

            print(f"✅ 添加成功: {product['name']} - ¥{product['price']}")
            added_count += 1

        except Exception as e:
            print(f"❌ 添加失败: {product['name']} - {e}")

    print(f"\n=== 完成 ===")
    print(f"新增: {added_count} 条")
    print(f"跳过: {skipped_count} 条")


if __name__ == "__main__":
    asyncio.run(add_products())
