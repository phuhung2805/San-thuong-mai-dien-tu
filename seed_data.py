import sys
import datetime
import secrets
import random
import json

try:
    sys.stdout.reconfigure(encoding='utf-8')
except Exception:
    pass

from app.database import engine, SessionLocal, Base
from app.models import (
    User, Shop, Product, Order, OrderItem, Package, EscrowWallet,
    OrderStatus, PackageStatus, EscrowStatus, UserRole, PaymentMethod,
    AuditLog, Review, OrderStatusHistory, WalletTransaction
)
from app.security import hash_password, generate_package_token

# Curated Unsplash photo pools per category with direct reliable IDs
PHOTO_POOLS = {
    "Điện tử & Công nghệ": [
        "https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1484704849700-f032a568e944?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1615663245857-ac93bb7c39e7?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1593642632823-8f785ba67e45?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1517336714731-489689fd1ca8?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1511707171634-5f897ff02aa9?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1546868871-7041f2a55e12?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1545454675-3531b543be5d?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1527443224154-c4a3942d3acf?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1588872657578-7efd1f1555ed?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1609081219090-a6d8173087ec?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1591488320449-011701bb6704?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1563245372-f21724e3856d?auto=format&fit=crop&w=500&q=80"
    ],
    "Thời trang nam & nữ": [
        "https://images.unsplash.com/photo-1625910513413-5bb1a4b86869?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1521572267360-ee0c2909d518?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1542291026-7eec264c27ff?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1541099649105-f69ad21f3246?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1591047139829-d91aecb6caea?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1524805444758-089113d48a6d?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1523275335684-37898b6baf30?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1608256246200-53e635b5b65f?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1576995853123-5a10305d93c0?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1595950653106-6c9ebd614d3a?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1602810318383-e386cc2a3ccf?auto=format&fit=crop&w=500&q=80"
    ],
    "Nhà cửa & Đời sống": [
        "https://images.unsplash.com/photo-1514432324607-a09d9b4aefdd?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1507473885765-e6ed057f782c?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1580481077167-334360e227a8?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1584269600464-37b1b58a9fe7?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1556911220-e15b29be8c8f?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1585771724684-38269d6639fd?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1616486338812-3dadae4b4ace?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1583847268964-b28dc8f51f92?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1517705008128-361805f42e86?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1556909114-f6e7ad7d3136?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1584622650111-993a426fbf0a?auto=format&fit=crop&w=500&q=80"
    ],
    "Mỹ phẩm & Chăm sóc cá nhân": [
        "https://images.unsplash.com/photo-1556228720-195a672e8a03?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1598440947619-2c35fc9aa908?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1617897903246-719242758050?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1592945403244-b3fbafd7f539?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1522337360788-8b13dee7a37e?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1608248597359-33824f9f75a6?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1571781926291-c477ebfd024b?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1512290900672-1f487e45e90d?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1620916566398-39f1143ab7be?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1535585209827-a15fcdbc4c2d?auto=format&fit=crop&w=500&q=80"
    ],
    "Sách & Văn phòng phẩm": [
        "https://images.unsplash.com/photo-1544716278-ca5e3f4abd8c?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1512820790803-83ca734da794?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1497633762265-9d179a990aa6?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1589829085413-56de8ae18c73?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1583485088034-697b5bc54ccd?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1532012164546-f432f2e37273?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1457369804613-52c61a468e7d?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1585776245991-cf89dd7fc73a?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1544947950-fa07a98d237f?auto=format&fit=crop&w=500&q=80",
        "https://images.unsplash.com/photo-1531346878377-a5be20888e57?auto=format&fit=crop&w=500&q=80"
    ]
}

def generate_catalog_products(shops):
    """
    Generate ~1,300 authentic, diverse e-commerce products across 5 categories.
    """
    random.seed(42) # Deterministic for consistent test reproduction
    products = []

    # 1. Electronics catalog generator (260 products)
    elec_brands = ["Sony", "Apple", "Logitech", "Keychron", "Dell", "ASUS ROG", "Samsung", "JBL", "Anker", "Razer", "Marshall", "Bose", "Ugreen", "Baseus", "Xiaomi", "Sennheiser", "Akko", "ViewSonic", "Lenovo"]
    elec_blueprints = [
        ("Tai nghe chụp tai chống ồn {brand} {model} Hi-Res", 1850000, 8900000, "Âm thanh vòm chất lượng cao, công nghệ chống ồn chủ động ANC tiên tiến, thời lượng pin lên đến 40 giờ."),
        ("Tai nghe True Wireless {brand} {model} chống nước IPX{num}", 450000, 4200000, "Kết nối Bluetooth 5.3 độ trễ cực thấp, đàm thoại khử ồn AI, hộp sạc nhanh Type-C."),
        ("Bàn phím cơ không dây {brand} {model} Gasket Mount", 1150000, 3950000, "Switch cơ học hotswap 5 pin, keycap PBT doubleshot bền bỉ, kết nối 3 chế độ Bluetooth/2.4G/Dây."),
        ("Chuột không dây công thái học {brand} {model} {num}k DPI", 380000, 2450000, "Thiết kế ôm sát lòng bàn tay chống mỏi cổ tay, mắt đọc quang học độ chính xác cao, click êm giảm ồn."),
        ("Loa Bluetooth di động chống nước {brand} {model} {num}W", 550000, 6800000, "Âm bass uy lực sống động, quai đeo tiện lợi, chuẩn chống nước IP67 kháng bụi và ngập nước."),
        ("Màn hình chuyên đồ họa & gaming {brand} {model} {num} inch", 3450000, 18900000, "Tấm nền IPS chuẩn màu 99% sRGB, tần số quét 165Hz mượt mà, viền siêu mỏng hiện đại."),
        ("Laptop mỏng nhẹ văn phòng & đồ họa {brand} {model}", 11500000, 38500000, "Vi xử lý thế hệ mới, RAM chuẩn DDR5 đa nhiệm mượt, vỏ kim loại nguyên khối sang trọng."),
        ("Củ sạc nhanh GaN {brand} {num}W 3 cổng sạc", 220000, 1450000, "Công nghệ bán dẫn GaN tỏa nhiệt thấp, hỗ trợ chuẩn PD 3.0 và QC 4.0 cho điện thoại và laptop."),
        ("Pin sạc dự phòng dung lượng cao {brand} {num}000mAh", 290000, 1250000, "Lõi pin Polymer cao cấp an toàn, màn hình LED hiển thị % pin chuẩn xác, hỗ trợ sạc nhanh 22.5W."),
        ("Cáp sạc nhanh Type-C to Type-C {brand} bọc dù {num}m", 65000, 350000, "Lõi đồng nguyên chất dẫn điện tối ưu, đầu cáp hợp kim nhôm chống đứt gãy gập gãy.")
    ]

    models_suffix = ["Pro", "Ultra", "Max", "Elite", "Plus", "SE", "Air", "Studio", "Master", "Prime", "Gaming", "Stealth", "V2", "X", "One"]
    
    count_elec = 0
    while count_elec < 260:
        bp = random.choice(elec_blueprints)
        brand = random.choice(elec_brands)
        model = f"{random.choice(models_suffix)} {random.randint(2, 9)}{random.choice(['S', 'X', 'M', ''])}"
        num = random.choice([5, 7, 24, 27, 32, 65, 100, 20, 10, 2])
        name = bp[0].format(brand=brand, model=model, num=num)
        price = round(random.uniform(bp[1], bp[2]) / 10000) * 10000
        desc = f"{bp[3]} Thương hiệu {brand} chính hãng phân phối tại Việt Nam, bảo hành 12 tháng 1 đổi 1."
        
        # Select images
        imgs = random.sample(PHOTO_POOLS["Điện tử & Công nghệ"], k=min(2, len(PHOTO_POOLS["Điện tử & Công nghệ"])))
        stock = random.choice([2, 3, 4]) if random.random() < 0.06 else random.randint(12, 160)
        sold = random.randint(10, 3500)
        rating = round(random.uniform(4.2, 5.0), 1)
        # Distribute shop
        shop = random.choice(shops)

        products.append({
            "shop_id": shop.id,
            "name": name,
            "description": desc,
            "price": float(price),
            "stock_quantity": stock,
            "sold_count": sold,
            "category": "Điện tử & Công nghệ",
            "images": json.dumps(imgs),
            "rating": rating
        })
        count_elec += 1

    # 2. Fashion catalog generator (260 products)
    fashion_brands = ["Coolmate", "Routine", "Canifa", "Uniqlo", "Zara", "Nike", "Adidas", "Biti's", "MLB", "Owen", "Aristino", "Levi's", "Casio", "Bellroy", "Torano", "GenViet", "Converse", "Vans"]
    fashion_blueprints = [
        ("Áo Polo nam pique thoáng khí {brand} {color}", 199000, 650000, "Vải dệt tổ ong dày dặn đứng form, công nghệ may chìm kháng khuẩn, không xù lông sau khi giặt máy."),
        ("Áo thun cổ tròn Cotton Compact {brand} {color}", 99000, 380000, "Chất liệu 100% Cotton chải kỹ siêu mềm mại, thấm hút mồ hôi tối đa, phong cách tối giản basic."),
        ("Áo sơ mi nam công sở sợi tre Bamboo {brand} {color}", 280000, 890000, "Sợi tre tự nhiên kháng khuẩn chống nhăn tự nhiên, form Regular Fit tôn dáng nam tính."),
        ("Áo khoác gió bomber 2 lớp {brand} cản gió chống nước", 350000, 1450000, "Khóa kéo kim loại trơn tru, lớp lót lưới thoáng khí, cổ và tay bo chun co giãn thoải mái."),
        ("Quần jean nam ống đứng Regular Fit {brand} {color}", 320000, 1650000, "Chất liệu denim co giãn nhẹ tạo cảm giác dễ chịu khi vận động, bền màu không phai."),
        ("Quần tây âu co giãn 4 chiều {brand} cạp viền thông minh", 290000, 950000, "Chất liệu tuytsi cao cấp hạn chế bám bụi, xếp ly sắc nét chuẩn phong cách quý ông."),
        ("Giày sneaker thể thao đế êm {brand} {color}", 450000, 3850000, "Đế đệm khí êm ái đàn hồi cao, thân giày dệt lưới thoáng khí, thiết kế trẻ trung năng động."),
        ("Balo laptop chống trộm đa năng {brand} 15.6 inch", 290000, 1250000, "Chất vải Oxford trượt nước chuyên dụng, ngăn chống sốc dày dặn, tích hợp cổng sạc USB bên ngoài."),
        ("Đồng hồ nam máy Quartz kính khoáng {brand} {color}", 650000, 4800000, "Chống nước 5ATM an toàn đi mưa rửa tay, vỏ thép không gỉ sáng bóng, dây da hoặc kim loại cao cấp."),
        ("Ví da bò sáp dáng đứng {brand} chống trộm RFID", 180000, 850000, "Da bò nguyên tấm càng dùng càng bóng đẹp, nhiều ngăn chứa thẻ tiện lợi, đường may thủ công tỉ mỉ.")
    ]
    colors = ["Đen Basic", "Trắng Tinh Khôi", "Xanh Navy", "Xám Tiêu", "Xanh Rêu", "Be Vintage", "Nâu Cà Phê", "Xanh Indigo"]

    count_fashion = 0
    while count_fashion < 260:
        bp = random.choice(fashion_blueprints)
        brand = random.choice(fashion_brands)
        color = random.choice(colors)
        name = bp[0].format(brand=brand, color=color)
        price = round(random.uniform(bp[1], bp[2]) / 10000) * 10000
        desc = f"{bp[3]} Hàng xuất xứ chính hãng {brand}, đủ size từ S đến XXL cho cả nam và nữ."
        imgs = random.sample(PHOTO_POOLS["Thời trang nam & nữ"], k=min(2, len(PHOTO_POOLS["Thời trang nam & nữ"])))
        stock = random.choice([1, 2, 4]) if random.random() < 0.06 else random.randint(15, 200)
        sold = random.randint(25, 4200)
        rating = round(random.uniform(4.3, 5.0), 1)
        shop = random.choice(shops)

        products.append({
            "shop_id": shop.id,
            "name": name,
            "description": desc,
            "price": float(price),
            "stock_quantity": stock,
            "sold_count": sold,
            "category": "Thời trang nam & nữ",
            "images": json.dumps(imgs),
            "rating": rating
        })
        count_fashion += 1

    # 3. Home & Living catalog generator (260 products)
    home_brands = ["Lock&Lock", "Thermos", "Philips", "Tefal", "Sunhouse", "Bear", "Xiaomi", "Elmich", "Sihoo", "Epione", "Bluestone", "Sharp", "Rạng Đông", "Stanley", "Everon", "Ru9"]
    home_blueprints = [
        ("Bình giữ nhiệt inox 316 {brand} {cap}ml hiển thị nhiệt độ", 150000, 750000, "Chất liệu inox y tế 316 an toàn tuyệt đối, giữ nóng 12h giữ lạnh 24h, màn hình LED cảm ứng thông minh."),
        ("Ly giữ nhiệt cầm tay có quai {brand} {cap}ml", 120000, 680000, "Thiết kế hiện đại, nắp đậy 2 chế độ uống trực tiếp hoặc cắm ống hút, bề mặt sơn nhám chống trầy."),
        ("Nồi chiên không dầu điện tử {brand} dung tích {cap}L", 890000, 3850000, "Công nghệ luân chuyển khí nóng Rapid Air giảm 85% lượng dầu mỡ, bảng điều khiển cảm ứng đa chế độ."),
        ("Nồi cơm điện cao tần IH {brand} lòng niêu dày 3mm", 950000, 4200000, "Nhiệt lượng tỏa đều giúp cơm dẻo ngọt từng hạt, hẹn giờ nấu thông minh, đa dạng thực đơn nấu cháo súp."),
        ("Quạt tháp lọc không khí ion âm {brand} điều khiển từ xa", 680000, 2800000, "Gió mát tự nhiên không gây bạt hơi, bộ lọc bụi mịn tích hợp, động cơ DC êm ái tiết kiệm điện năng."),
        ("Ghế công thái học lưới thoáng khí {brand} đỡ lưng tự động", 1450000, 8900000, "Tựa lưng 2 mảnh ôm sát cột sống, kê tay 3D điều chỉnh linh hoạt, ngả lưng thư giãn 135 độ."),
        ("Bàn nâng hạ độ cao thông minh {brand} 2 động cơ", 3200000, 11500000, "Mặt bàn gỗ sồi chống trầy, bộ điều khiển cảm ứng nhớ 4 vị trí làm việc đứng/ngồi chống mỏi lưng."),
        ("Đèn bàn LED chống cận thị bảo vệ mắt {brand}", 180000, 950000, "Ánh sáng chuẩn RG0 không ánh sáng xanh gây hại, chỉ số hoàn màu Ra>95, điều chỉnh độ sáng vô cấp."),
        ("Máy xay sinh tố cầm tay mini {brand} cối thủy tinh", 240000, 850000, "Lưỡi dao thép không gỉ sắc bén, pin sạc Type-C tiện lợi mang theo đi làm đi du lịch dã ngoại."),
        ("Gối ngủ công thái học Memory Foam {brand} chống đau mỏi vai gáy", 195000, 890000, "Chất liệu cao su non nguyên khối định hình đốt sống cổ, vỏ bọc vải sinh học mềm mại thoáng khí.")
    ]
    capacities = [450, 600, 750, 900, 5, 6, 8]

    count_home = 0
    while count_home < 260:
        bp = random.choice(home_blueprints)
        brand = random.choice(home_brands)
        cap = random.choice(capacities)
        name = bp[0].format(brand=brand, cap=cap)
        price = round(random.uniform(bp[1], bp[2]) / 10000) * 10000
        desc = f"{bp[3]} Sản phẩm phân phối chính hãng {brand}, cam kết đầy đủ hóa đơn bảo hành."
        imgs = random.sample(PHOTO_POOLS["Nhà cửa & Đời sống"], k=min(2, len(PHOTO_POOLS["Nhà cửa & Đời sống"])))
        stock = random.choice([2, 4, 5]) if random.random() < 0.06 else random.randint(10, 140)
        sold = random.randint(15, 3800)
        rating = round(random.uniform(4.4, 5.0), 1)
        shop = random.choice(shops)

        products.append({
            "shop_id": shop.id,
            "name": name,
            "description": desc,
            "price": float(price),
            "stock_quantity": stock,
            "sold_count": sold,
            "category": "Nhà cửa & Đời sống",
            "images": json.dumps(imgs),
            "rating": rating
        })
        count_home += 1

    # 4. Cosmetics & Personal Care generator (260 products)
    cosmetic_brands = ["La Roche-Posay", "Paula's Choice", "Cosrx", "Simple", "The Ordinary", "Cerave", "Klairs", "Vichy", "Anessa", "Bioderma", "Cocoon", "L'Oreal", "Dior", "Chanel", "Narciso Rodriguez", "3CE", "Maybelline"]
    cosmetic_blueprints = [
        ("Sữa rửa mặt tạo bọt dịu nhẹ kiểm soát nhờn {brand} {vol}ml", 120000, 520000, "Độ pH chuẩn 5.5 giúp làm sạch sâu lỗ chân lông mà không làm khô căng da, an toàn cho da mụn nhạy cảm."),
        ("Kem chống nắng phổ rộng kiềm dầu nâng tone {brand} SPF50+ {vol}ml", 220000, 950000, "Màng lọc chống nắng tiên tiến bảo vệ da khỏi tia UVA/UVB và ánh sáng xanh, kháng nước và mồ hôi tối ưu."),
        ("Serum phục hồi da cấp ẩm B5 + HA {brand} {vol}ml", 185000, 1450000, "Công thức giàu Vitamin B5 và Axit Hyaluronic đa phân tử giúp tái tạo màng ẩm tự nhiên, làm dịu da tức thì."),
        ("Nước tẩy trang dịu nhẹ Micellar Water {brand} {vol}ml", 95000, 480000, "Công nghệ hạt micelle hút sạch dầu thừa và lớp trang điểm chống nước, không chứa cồn hay paraben."),
        ("Nước hoa hồng cân bằng ẩm se khít lỗ chân lông {brand} {vol}ml", 140000, 680000, "Chiết xuất thảo mộc lành tính làm dịu mẩn đỏ, cân bằng độ pH tự nhiên, tạo tiền đề hấp thụ dưỡng chất."),
        ("Kem dưỡng ẩm phục hồi hàng rào bảo vệ da {brand} {vol}ml", 195000, 1150000, "Bổ sung Ceramide và Niacinamide dưỡng ẩm sâu suốt 48h, giúp da luôn căng mọng và săn chắc."),
        ("Tẩy da chết toàn thân cà phê Đắk Lắk {brand} {vol}g", 85000, 250000, "Hạt cà phê nguyên chất xay nhuyễn kết hợp bơ ca cao Tiền Giang giúp da mịn màng, làm đều màu da cơ thể."),
        ("Dầu gội bưởi ngăn rụng tóc & kích thích mọc tóc {brand} {vol}ml", 110000, 450000, "Chiết xuất tinh dầu vỏ bưởi tự nhiên cùng vitamin B5 nuôi dưỡng nang tóc chắc khỏe từ gốc tới ngọn."),
        ("Nước hoa cao cấp hương gỗ trầm ấm {brand} EDP {vol}ml", 650000, 4200000, "Độ lưu hương bền bỉ từ 8 đến 12 giờ, tầng hương sang trọng quyến rũ thích hợp cho các buổi tiệc dạ hội."),
        ("Son kem lì mịn môi lâu trôi Velvet Lip Tint {brand}", 145000, 650000, "Chất son velvet mịn mượt như nhung, màu son lên chuẩn chỉ sau một lần quẹt, không gây khô tróc rãnh môi.")
    ]
    volumes = [50, 100, 150, 200, 300, 500]

    count_cosmetics = 0
    while count_cosmetics < 260:
        bp = random.choice(cosmetic_blueprints)
        brand = random.choice(cosmetic_brands)
        vol = random.choice(volumes)
        name = bp[0].format(brand=brand, vol=vol)
        price = round(random.uniform(bp[1], bp[2]) / 10000) * 10000
        desc = f"{bp[3]} Sản phẩm có tem phụ tiếng Việt và tem chống hàng giả niêm phong từ {brand}."
        imgs = random.sample(PHOTO_POOLS["Mỹ phẩm & Chăm sóc cá nhân"], k=min(2, len(PHOTO_POOLS["Mỹ phẩm & Chăm sóc cá nhân"])))
        stock = random.choice([3, 4, 5]) if random.random() < 0.06 else random.randint(20, 250)
        sold = random.randint(40, 5000)
        rating = round(random.uniform(4.5, 5.0), 1)
        shop = random.choice(shops)

        products.append({
            "shop_id": shop.id,
            "name": name,
            "description": desc,
            "price": float(price),
            "stock_quantity": stock,
            "sold_count": sold,
            "category": "Mỹ phẩm & Chăm sóc cá nhân",
            "images": json.dumps(imgs),
            "rating": rating
        })
        count_cosmetics += 1

    # 5. Books & Stationery generator (260 products)
    book_titles = [
        ("Sách: Clean Code - Nghệ Thuật Viết Code Sạch (Robert C. Martin)", 185000, 320000, "Cẩm nang gối đầu giường của mọi lập trình viên chuyên nghiệp, rèn luyện tư duy thiết kế phần mềm sạch."),
        ("Sách: Thiết Kế Hệ Thống Chịu Tải Cao (Designing Data-Intensive Applications)", 245000, 450000, "Kiến trúc hệ thống phân tán, xử lý hàng triệu request với cơ sở dữ liệu lớn, hàng đợi và cache."),
        ("Sách: Kiến Trúc Microservices Thực Chiến Với Docker & Kubernetes", 160000, 380000, "Hướng dẫn từng bước xây dựng, triển khai và giám sát hệ thống cụm container trên môi trường Cloud."),
        ("Sách: Tối Ưu Hóa Thuật Toán & Cấu Trúc Dữ Liệu Nâng Cao Bằng Python", 140000, 290000, "Phân tích độ phức tạp thời gian/không gian, giải thuật nâng cao áp dụng thực tế và phỏng vấn Big Tech."),
        ("Sách: Trí Tuệ Nhân Tạo & Deep Learning Thực Chiến (AI & Deep Learning)", 220000, 420000, "Nền tảng mạng nơ-ron tích chập CNN, Transformer, ứng dụng mô hình ngôn ngữ lớn LLM."),
        ("Sách: Lập Trình Frontend Hiện Đại Với React, TypeScript & Next.js", 150000, 310000, "Tối ưu Server-Side Rendering, quản lý State chuyên sâu và xây dựng giao diện chuẩn UI/UX."),
        ("Sách: Tư Duy Nhanh Và Chậm (Thinking, Fast and Slow - Daniel Kahneman)", 125000, 240000, "Tác phẩm kinh điển đạt giải Nobel kinh tế lý giải hai hệ thống tư duy chi phối mọi quyết định con người."),
        ("Sách: Đắc Nhân Tâm (Bản dịch kinh điển phát hành độc quyền - Dale Carnegie)", 75000, 160000, "Nghệ thuật thu phục lòng người, tạo dựng mối quan hệ bền vững và thành công trong sự nghiệp."),
        ("Sách: Tâm Lý Học Về Tiền (The Psychology of Money - Morgan Housel)", 95000, 190000, "Những bài học vượt thời gian về sự giàu có, lòng tham và hạnh phúc khi quản lý tài chính cá nhân."),
        ("Sách: Khởi Nghiệp Tinh Gọn (The Lean Startup - Eric Ries)", 110000, 220000, "Mô hình thử nghiệm sản phẩm tinh gọn giúp doanh nghiệp tránh lãng phí nguồn lực và bứt phá tăng trưởng."),
        ("Sách: Chiến Lược Đại Dương Xanh (Blue Ocean Strategy)", 135000, 260000, "Cách tạo ra khoảng trống thị trường không có cạnh tranh và khiến đối thủ trở nên không còn quan trọng."),
        ("Bút ký kim loại khắc tên cao cấp {brand} ngòi dạ bi 0.5mm", 120000, 850000, "Vỏ kim loại sơn tĩnh điện sang trọng, nét mực trơn đều không lem, kèm hộp quà tặng cao cấp."),
        ("Bút máy cao cấp {brand} ngòi mạ vàng F kèm pít-tông bơm mực", 250000, 1850000, "Nét chữ thanh đậm êm ái, thân bút cân bằng trọng lượng chuẩn xác, nắp kim loại chạm khắc tinh xảo."),
        ("Sổ tay da thật bìa còng Vintage {brand} giấy 100gsm chống thấm", 140000, 480000, "Bìa da bò sáp tự nhiên phong cách cổ điển, ruột giấy kẻ ngang dày dặn không lem khi viết bút mực."),
        ("Bộ bút highlight dạ quang Pastel {brand} 6 màu chống lóa", 45000, 150000, "Tone màu pastel dịu mắt giúp việc ghi chú và học tập thêm phần hứng khởi, mực mau khô không thấm sang trang sau."),
        ("Sổ lò xo bìa cứng ghi chép đa năng Klong 200 trang A5", 35000, 95000, "Giấy định lượng 100gsm chống lóa mỏi mắt, gáy lò xo đôi lật mở 360 độ tiện lợi.")
    ]
    stat_brands = ["Parker", "Lamy", "Moleskine", "Klong", "Campus", "Pentel", "Pilot", "Tombow"]

    count_books = 0
    while count_books < 260:
        item = random.choice(book_titles)
        brand = random.choice(stat_brands)
        name = item[0].format(brand=brand)
        price = round(random.uniform(item[1], item[2]) / 1000) * 1000
        desc = f"{item[3]} Bản in mới nhất phát hành bởi NXB uy tín, giấy bãi bằng cao cấp bảo vệ mắt."
        imgs = random.sample(PHOTO_POOLS["Sách & Văn phòng phẩm"], k=min(2, len(PHOTO_POOLS["Sách & Văn phòng phẩm"])))
        stock = random.choice([2, 3, 5]) if random.random() < 0.06 else random.randint(15, 180)
        sold = random.randint(30, 4500)
        rating = round(random.uniform(4.5, 5.0), 1)
        shop = random.choice(shops)

        products.append({
            "shop_id": shop.id,
            "name": name,
            "description": desc,
            "price": float(price),
            "stock_quantity": stock,
            "sold_count": sold,
            "category": "Sách & Văn phòng phẩm",
            "images": json.dumps(imgs),
            "rating": rating
        })
        count_books += 1

    return products

def seed():
    print(">>> Initializing clean database migration...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()

    # Clear tables
    db.query(WalletTransaction).delete()
    db.query(OrderStatusHistory).delete()
    db.query(Review).delete()
    db.query(AuditLog).delete()
    db.query(EscrowWallet).delete()
    db.query(Package).delete()
    db.query(OrderItem).delete()
    db.query(Order).delete()
    db.query(Product).delete()
    db.query(Shop).delete()
    db.query(User).delete()
    db.commit()

    print(">>> Seeding Users (Admin, Shop, Shipper, Buyer & Merchant network)...")
    # 1. Admin
    admin = User(
        email="admin@ecommerce.vn",
        password_hash=hash_password("Password123!"),
        full_name="Quản Trị Viên Hệ Thống",
        phone="0909999999",
        role=UserRole.ADMIN,
        fraud_score=0
    )

    # 2. Shop 1 (TechStore Hanoi)
    shop1_user = User(
        email="shop1@techstore.vn",
        password_hash=hash_password("Password123!"),
        full_name="Nguyễn Văn Shop (TechStore)",
        phone="0901111111",
        role=UserRole.SHOP,
        fraud_score=0
    )

    # 3. Shop 2 (FashionHub Saigon)
    shop2_user = User(
        email="shop2@fashionhub.vn",
        password_hash=hash_password("Password123!"),
        full_name="Trần Thị Shop (FashionHub)",
        phone="0902222222",
        role=UserRole.SHOP,
        fraud_score=0
    )

    # 4. Shipper
    shipper = User(
        email="shipper@fastship.vn",
        password_hash=hash_password("Password123!"),
        full_name="Lê Văn Shipper (FastShip)",
        phone="0987654321",
        role=UserRole.SHIPPER,
        fraud_score=0
    )

    # 5. Buyer
    buyer = User(
        email="buyer@customer.vn",
        password_hash=hash_password("Password123!"),
        full_name="Phạm Thị Khách Hàng (VIP Buyer)",
        phone="0912345678",
        role=UserRole.BUYER,
        fraud_score=0
    )

    # Additional merchant users for multi-region network
    shop3_user = User(email="shop3@homeliving.vn", password_hash=hash_password("Password123!"), full_name="Hoàng Văn Gia Dụng (HomeLiving)", phone="0903333333", role=UserRole.SHOP)
    shop4_user = User(email="shop4@beautycare.vn", password_hash=hash_password("Password123!"), full_name="Vũ Thị Mỹ Phẩm (BeautyCare)", phone="0904444444", role=UserRole.SHOP)
    shop5_user = User(email="shop5@bookworm.vn", password_hash=hash_password("Password123!"), full_name="Đặng Văn Tri Thức (BookWorm)", phone="0905555555", role=UserRole.SHOP)
    shop6_user = User(email="shop6@digitalzone.vn", password_hash=hash_password("Password123!"), full_name="Bùi Văn Công Nghệ (DigitalZone)", phone="0906666666", role=UserRole.SHOP)
    shop7_user = User(email="shop7@giftstationery.vn", password_hash=hash_password("Password123!"), full_name="Ngô Thị Quà Tặng (GiftShop)", phone="0907777777", role=UserRole.SHOP)
    shop8_user = User(email="shop8@tienichbd.vn", password_hash=hash_password("Password123!"), full_name="Lý Văn Tiện Ích (Tiện Ích 247)", phone="0908888888", role=UserRole.SHOP)

    db.add_all([admin, shop1_user, shop2_user, shipper, buyer, shop3_user, shop4_user, shop5_user, shop6_user, shop7_user, shop8_user])
    db.commit()

    print(">>> Seeding Multi-Region Shops (Hà Nội, Thái Nguyên, TP.HCM, Đà Nẵng, Cần Thơ, Hải Phòng)...")
    # Shop 1: In Hanoi (closest to buyer at 21.0360, 105.7950) -> distance ~ 0.59 km
    shop1 = Shop(
        owner_id=shop1_user.id,
        shop_name="TechStore Official Hà Nội",
        address="Số 123 Đường Cầu Giấy, Phường Quan Hoa, Quận Cầu Giấy, Hà Nội",
        latitude=21.0333,
        longitude=105.7997,
        commission_rate=0.05,
        wallet_balance=500000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 2: In HCMC (furthest) -> distance ~ 1130 km
    shop2 = Shop(
        owner_id=shop2_user.id,
        shop_name="FashionHub Lifestyle Sài Gòn",
        address="Số 88 Đường Nguyễn Huệ, Phường Bến Nghé, Quận 1, TP. Hồ Chí Minh",
        latitude=10.7769,
        longitude=106.7009,
        commission_rate=0.04,
        wallet_balance=1200000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 3: Thai Nguyen -> distance ~ 65 km
    shop3 = Shop(
        owner_id=shop3_user.id,
        shop_name="Gia Dụng Thông Minh Thái Nguyên",
        address="Số 45 Đường Hoàng Văn Thụ, TP. Thái Nguyên, Tỉnh Thái Nguyên",
        latitude=21.5928,
        longitude=105.8442,
        commission_rate=0.05,
        wallet_balance=750000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 4: Da Nang -> distance ~ 600 km
    shop4 = Shop(
        owner_id=shop4_user.id,
        shop_name="BeautyCare Center Đà Nẵng",
        address="Số 204 Đường Bạch Đằng, Quận Hải Châu, TP. Đà Nẵng",
        latitude=16.0544,
        longitude=108.2022,
        commission_rate=0.05,
        wallet_balance=620000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 5: Hanoi Hoan Kiem -> distance ~ 6.2 km
    shop5 = Shop(
        owner_id=shop5_user.id,
        shop_name="Tiệm Sách Tri Thức Hoàn Kiếm",
        address="Số 12 Phố Đinh Lễ, Phường Tràng Tiền, Quận Hoàn Kiếm, Hà Nội",
        latitude=21.0285,
        longitude=105.8542,
        commission_rate=0.03,
        wallet_balance=450000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 6: Can Tho -> distance ~ 1250 km
    shop6 = Shop(
        owner_id=shop6_user.id,
        shop_name="Digital Zone Cần Thơ",
        address="Số 30 Đường 30 Tháng 4, Quận Ninh Kiều, TP. Cần Thơ",
        latitude=10.0452,
        longitude=105.7469,
        commission_rate=0.05,
        wallet_balance=380000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 7: Hai Phong -> distance ~ 95 km
    shop7 = Shop(
        owner_id=shop7_user.id,
        shop_name="Văn Phòng Phẩm & Quà Tặng Hải Phòng",
        address="Số 72 Đường Lạch Tray, Quận Ngô Quyền, TP. Hải Phòng",
        latitude=20.8449,
        longitude=106.6881,
        commission_rate=0.04,
        wallet_balance=510000.0,
        shop_secret=secrets.token_hex(32)
    )

    # Shop 8: Binh Duong -> distance ~ 1110 km
    shop8 = Shop(
        owner_id=shop8_user.id,
        shop_name="Siêu Thị Tiện Ích Bình Dương",
        address="Số 150 Đại Lộ Bình Dương, TP. Thủ Dầu Một, Tỉnh Bình Dương",
        latitude=10.9805,
        longitude=106.6519,
        commission_rate=0.05,
        wallet_balance=890000.0,
        shop_secret=secrets.token_hex(32)
    )

    all_shops = [shop1, shop2, shop3, shop4, shop5, shop6, shop7, shop8]
    db.add_all(all_shops)
    db.commit()

    print(">>> Seeding Essential Products (p1 to p5 for Orders and Verification)...")
    # Preserved p1 to p5 to ensure pre-packaged orders and tests continue to work flawlessly
    p1 = Product(
        shop_id=shop1.id,
        name="Tai nghe Bluetooth Chống Ồn Cao Cấp Sony WH-1000XM5",
        description="Tai nghe chụp tai chống ồn hàng đầu với chip xử lý V1, âm thanh Hi-Res Audio, đàm thoại chuẩn mực.",
        price=6990000.0,
        stock_quantity=15,
        sold_count=24,
        category="Điện tử & Công nghệ",
        images='["https://images.unsplash.com/photo-1505740420928-5e560c06d30e?auto=format&fit=crop&w=500&q=80","https://images.unsplash.com/photo-1484704849700-f032a568e944?auto=format&fit=crop&w=500&q=80"]',
        rating=4.9
    )

    p2 = Product(
        shop_id=shop1.id,
        name="Bàn phím cơ không dây Keychron K2 Pro QMK/VIA",
        description="Bàn phím cơ Layout 75% gọn gàng, switch cơ học gõ êm, kết nối đa thiết bị Bluetooth 5.1 và Type-C.",
        price=2250000.0,
        stock_quantity=3,  # <= 5 to trigger Low Stock Alert!
        sold_count=18,
        category="Điện tử & Công nghệ",
        images='["https://images.unsplash.com/photo-1587829741301-dc798b83add3?auto=format&fit=crop&w=500&q=80"]',
        rating=4.8
    )

    p3 = Product(
        shop_id=shop1.id,
        name="Chuột công thái học không dây Logitech MX Master 3S",
        description="Cuộn siêu tốc MagSpeed 1000 dòng/giây, click êm giảm 90% tiếng ồn, cảm biến Darkfield 8000 DPI.",
        price=1890000.0,
        stock_quantity=25,
        sold_count=42,
        category="Điện tử & Công nghệ",
        images='["https://images.unsplash.com/photo-1615663245857-ac93bb7c39e7?auto=format&fit=crop&w=500&q=80"]',
        rating=4.9
    )

    p4 = Product(
        shop_id=shop2.id,
        name="Áo Polo Nam Nano Thoáng Khí Chống Nhăn",
        description="Chất liệu Nano pha Spandex co giãn 4 chiều, thấm hút mồ hôi tối đa, lịch lãm phong cách doanh nhân trẻ.",
        price=350000.0,
        stock_quantity=4,  # <= 5 to trigger Low Stock Alert!
        sold_count=95,
        category="Thời trang nam & nữ",
        images='["https://images.unsplash.com/photo-1625910513413-5bb1a4b86869?auto=format&fit=crop&w=500&q=80"]',
        rating=4.7
    )

    p5 = Product(
        shop_id=shop2.id,
        name="Balo Laptop Chống Trộm WaterProof 15.6 inch",
        description="Khóa mã số TSA chống trộm, cổng sạc USB tích hợp bên hông, vải Oxford chống thấm nước chuyên dụng.",
        price=480000.0,
        stock_quantity=30,
        sold_count=12,
        category="Thời trang nam & nữ",
        images='["https://images.unsplash.com/photo-1553062407-98eeb64c6a62?auto=format&fit=crop&w=500&q=80"]',
        rating=4.6
    )

    db.add_all([p1, p2, p3, p4, p5])
    db.commit()

    print(">>> Generating Rich Catalog of ~1,300 Products across 5 Categories...")
    catalog_data = generate_catalog_products(all_shops)
    catalog_models = [
        Product(
            shop_id=item["shop_id"],
            name=item["name"],
            description=item["description"],
            price=item["price"],
            stock_quantity=item["stock_quantity"],
            sold_count=item["sold_count"],
            category=item["category"],
            images=item["images"],
            rating=item["rating"]
        ) for item in catalog_data
    ]
    # Fast bulk insert
    db.add_all(catalog_models)
    db.commit()
    print(f">>> Successfully seeded {len(catalog_models) + 5} total products!")

    print(">>> Creating Pre-Packaged Order #1 (PACKED, Ready for Shipper Handshake 1)...")
    order1 = Order(
        buyer_id=buyer.id,
        shop_id=shop1.id,
        total_amount=1890000.0,
        shipping_fee=25000.0,
        final_amount=1915000.0,
        status=OrderStatus.PACKED,
        shipping_address="Số 45 Ngõ 123 Đường Cầu Giấy, Phường Dịch Vọng, Quận Cầu Giấy, Hà Nội",
        buyer_latitude=21.0360,
        buyer_longitude=105.7950,
        masked_phone="091****678",
        payment_method=PaymentMethod.WALLET_ESCROW,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=2)
    )
    db.add(order1)
    db.flush()

    item1 = OrderItem(
        order_id=order1.id,
        product_id=p3.id,
        shop_id=shop1.id,
        quantity=1,
        unit_price=1890000.0
    )
    db.add(item1)

    # Package for Order 1 with HMAC Anti-Tamper QR
    token_str1, salt1, sig1, qr_b64_1 = generate_package_token(order1.id, shop1.id, shop1.shop_secret)
    pkg1 = Package(
        order_id=order1.id,
        shop_id=shop1.id,
        shipper_id=None,
        package_token_hash=sig1,
        salt=salt1,
        qr_code_data=token_str1,
        qr_image_base64=qr_b64_1,
        status=PackageStatus.CREATED,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=1)
    )
    db.add(pkg1)

    escrow1 = EscrowWallet(
        order_id=order1.id,
        buyer_id=buyer.id,
        shop_id=shop1.id,
        amount=order1.final_amount,
        commission_fee=round(order1.final_amount * shop1.commission_rate, 2),
        net_payout=round(order1.final_amount * (1 - shop1.commission_rate), 2),
        status=EscrowStatus.HELD
    )
    db.add(escrow1)

    # Order 1 status history
    h1_1 = OrderStatusHistory(
        order_id=order1.id,
        old_status=None,
        new_status=OrderStatus.PAID_ESCROW,
        changed_by_user_id=buyer.id,
        notes="Khách hàng đặt hàng thành công qua Ví Ký Quỹ Escrow.",
        created_at=order1.created_at
    )
    h1_2 = OrderStatusHistory(
        order_id=order1.id,
        old_status=OrderStatus.PAID_ESCROW,
        new_status=OrderStatus.PACKED,
        changed_by_user_id=shop1_user.id,
        notes="Shop đã đóng gói kiện hàng và dán tem QR niêm phong HMAC-SHA256.",
        created_at=order1.created_at + datetime.timedelta(minutes=30)
    )
    db.add_all([h1_1, h1_2])

    print(">>> Creating Pre-Packaged Order #2 (IN_TRANSIT, Ready for Buyer Handshake 2 Verification)...")
    order2 = Order(
        buyer_id=buyer.id,
        shop_id=shop1.id,
        total_amount=2250000.0,
        shipping_fee=20000.0,
        final_amount=2270000.0,
        status=OrderStatus.IN_TRANSIT,
        shipping_address="Số 45 Ngõ 123 Đường Cầu Giấy, Phường Dịch Vọng, Quận Cầu Giấy, Hà Nội",
        buyer_latitude=21.0360,
        buyer_longitude=105.7950,
        masked_phone="091****678",
        payment_method=PaymentMethod.VNPAY_ESCROW,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=5)
    )
    db.add(order2)
    db.flush()

    item2 = OrderItem(
        order_id=order2.id,
        product_id=p2.id,
        shop_id=shop1.id,
        quantity=1,
        unit_price=2250000.0
    )
    db.add(item2)

    token_str2, salt2, sig2, qr_b64_2 = generate_package_token(order2.id, shop1.id, shop1.shop_secret)
    pkg2 = Package(
        order_id=order2.id,
        shop_id=shop1.id,
        shipper_id=shipper.id,
        package_token_hash=sig2,
        salt=salt2,
        qr_code_data=token_str2,
        qr_image_base64=qr_b64_2,
        status=PackageStatus.PICKED_UP,
        created_at=datetime.datetime.utcnow() - datetime.timedelta(hours=4)
    )
    db.add(pkg2)

    escrow2 = EscrowWallet(
        order_id=order2.id,
        buyer_id=buyer.id,
        shop_id=shop1.id,
        amount=order2.final_amount,
        commission_fee=round(order2.final_amount * shop1.commission_rate, 2),
        net_payout=round(order2.final_amount * (1 - shop1.commission_rate), 2),
        status=EscrowStatus.HELD
    )
    db.add(escrow2)

    # Order 2 status history
    h2_1 = OrderStatusHistory(
        order_id=order2.id,
        old_status=None,
        new_status=OrderStatus.PAID_ESCROW,
        changed_by_user_id=buyer.id,
        notes="Đơn hàng được thanh toán ký quỹ qua VNPAY Escrow.",
        created_at=order2.created_at
    )
    h2_2 = OrderStatusHistory(
        order_id=order2.id,
        old_status=OrderStatus.PAID_ESCROW,
        new_status=OrderStatus.PACKED,
        changed_by_user_id=shop1_user.id,
        notes="TechStore đóng gói và dán tem QR niêm phong.",
        created_at=order2.created_at + datetime.timedelta(minutes=20)
    )
    h2_3 = OrderStatusHistory(
        order_id=order2.id,
        old_status=OrderStatus.PACKED,
        new_status=OrderStatus.IN_TRANSIT,
        changed_by_user_id=shipper.id,
        notes=f"Tài xế {shipper.full_name} đã quét mã nhận hàng tại kho TechStore (Handshake 1).",
        created_at=order2.created_at + datetime.timedelta(hours=1)
    )
    db.add_all([h2_1, h2_2, h2_3])

    # Initial Shop Wallet Transactions
    for s in all_shops:
        tx = WalletTransaction(
            shop_id=s.id,
            order_id=None,
            amount=s.wallet_balance,
            transaction_type="INITIAL_BALANCE",
            balance_after=s.wallet_balance,
            description="Số dư ban đầu của gian hàng",
            created_at=datetime.datetime.utcnow() - datetime.timedelta(days=1)
        )
        db.add(tx)

    # Initial Audit Logs
    audit1 = AuditLog(
        event_type="TOKEN_GENERATED",
        order_id=order1.id,
        package_id=pkg1.id,
        user_id=shop1_user.id,
        details="Generated anti-tamper QR packaging token for Order #1"
    )
    audit2 = AuditLog(
        event_type="HANDSHAKE_PICKUP",
        order_id=order2.id,
        package_id=pkg2.id,
        user_id=shipper.id,
        details=f"Shipper {shipper.full_name} picked up Package for Order #2 from TechStore warehouse"
    )
    db.add_all([audit1, audit2])

    db.commit()
    db.close()
    print("=================================================================")
    print(f" Seed Data Created Successfully with {len(catalog_models) + 5} Products!")
    print(" 5 Categories: Điện tử & Công nghệ, Thời trang nam & nữ, Nhà cửa & Đời sống, Mỹ phẩm & Chăm sóc cá nhân, Sách & Văn phòng phẩm")
    print(f" 8 Multi-Region Shops: Hà Nội, Thái Nguyên, TP.HCM, Đà Nẵng, Cần Thơ, Hải Phòng, Bình Dương")
    print(" Test Accounts (Password: Password123!):")
    print("   1. Admin:   admin@ecommerce.vn")
    print("   2. Shop:    shop1@techstore.vn")
    print("   3. Shop 2:  shop2@fashionhub.vn")
    print("   4. Shipper: shipper@fastship.vn")
    print("   5. Buyer:   buyer@customer.vn")
    print("=================================================================")

if __name__ == "__main__":
    seed()
