import sqlite3
import os
import pandas as pd
import hashlib
from dotenv import load_dotenv

load_dotenv()

# Đường dẫn database lấy từ file .env
DB_PATH = os.getenv("DB_PATH", r"D:\shared_data\jobs.db")


def get_connection():
    """Kết nối đến database chung"""
    return sqlite3.connect(DB_PATH)


def get_all_candidates():
    """Lấy tất cả ứng viên"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM candidates ORDER BY id DESC")
    results = c.fetchall()
    conn.close()
    return results


def search_candidates(keyword=None, visa=None, location=None):
    """Tìm kiếm ứng viên theo bộ lọc"""
    conn = get_connection()
    c = conn.cursor()
    query = "SELECT * FROM candidates WHERE 1=1"
    params = []
    if keyword:
        query += " AND raw_content LIKE ?"
        params.append(f"%{keyword}%")
    if visa:
        query += " AND visa_mong_muon LIKE ?"
        params.append(f"%{visa}%")
    if location:
        query += " AND dia_diem LIKE ?"
        params.append(f"%{location}%")
    c.execute(query, params)
    results = c.fetchall()
    conn.close()
    return results


def update_status(candidate_id, new_status):
    """Cập nhật trạng thái ứng viên theo ID."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE candidates SET status = ? WHERE id = ?", (new_status, candidate_id))
    conn.commit()
    conn.close()
    return True


def update_notes(candidate_id, new_notes):
    """Cập nhật ghi chú cho ứng viên theo ID."""
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE candidates SET notes = ? WHERE id = ?", (new_notes, candidate_id))
    conn.commit()
    conn.close()
    return True

def add_assigned_column_if_not_exists():
    """Tự động thêm cột assigned_to nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE candidates ADD COLUMN assigned_to TEXT DEFAULT '';")
        conn.commit()
        print("✅ Đã thêm cột 'assigned_to' vào Database thành công!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'assigned_to' đã tồn tại sẵn.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

def update_assigned_to(candidate_id, assigned_to):
    """Cập nhật người phụ trách cho ứng viên"""
    conn = get_connection()
    c = conn.cursor()
    c.execute("UPDATE candidates SET assigned_to = ? WHERE id = ?", (assigned_to, candidate_id))
    conn.commit()
    conn.close()
    return True

def add_status_column_if_not_exists():
    """Tự động thêm cột status nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE candidates ADD COLUMN status TEXT DEFAULT 'Mới';")
        conn.commit()
        print("✅ Đã thêm cột 'status' vào Database thành công!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'status' đã tồn tại sẵn trong Database.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()


def add_notes_column_if_not_exists():
    """Tự động thêm cột notes nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE candidates ADD COLUMN notes TEXT DEFAULT '';")
        conn.commit()
        print("✅ Đã thêm cột 'notes' vào Database thành công!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'notes' đã tồn tại sẵn trong Database.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()


def add_created_at_column():
    """Thêm cột created_at nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE candidates ADD COLUMN created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP;")
        conn.commit()
        print("✅ Đã thêm cột 'created_at' vào Database!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'created_at' đã tồn tại.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()


def create_interaction_log_table():
    """Tạo bảng lịch sử tương tác nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS interaction_log (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER,
            action TEXT,
            old_value TEXT,
            new_value TEXT,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (candidate_id) REFERENCES candidates(id)
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'interaction_log' đã sẵn sàng!")


def log_interaction(candidate_id, action, old_value=None, new_value=None):
    """Ghi lại lịch sử tương tác"""
    conn = get_connection()
    c = conn.cursor()
    c.execute(
        "INSERT INTO interaction_log (candidate_id, action, old_value, new_value) VALUES (?, ?, ?, ?)",
        (candidate_id, action, old_value, new_value)
    )
    conn.commit()
    conn.close()


def get_interaction_history(candidate_id):
    """Lấy lịch sử tương tác của một ứng viên"""
    conn = get_connection()
    df = pd.read_sql_query(
        "SELECT action, old_value, new_value, created_at FROM interaction_log WHERE candidate_id = ? ORDER BY created_at DESC",
        conn, params=(candidate_id,)
    )
    conn.close()
    return df


def test_connection():
    """Test kết nối database"""
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM candidates")
        count = c.fetchone()[0]
        conn.close()
        print(f"✅ Kết nối thành công! Tổng số ứng viên: {count}")
        return True
    except Exception as e:
        print(f"❌ Lỗi kết nối: {e}")
        return False

def create_appointments_table():
    """Tạo bảng lịch hẹn nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS appointments (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER,
            title TEXT,
            appointment_date TIMESTAMP,
            note TEXT,
            status TEXT DEFAULT 'Chưa xong',
            FOREIGN KEY (candidate_id) REFERENCES candidates(id)
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'appointments' đã sẵn sàng!")

def add_contact_columns_if_not_exists():
    """Thêm cột phone và address nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE candidates ADD COLUMN phone TEXT DEFAULT '';")
        c.execute("ALTER TABLE candidates ADD COLUMN address TEXT DEFAULT '';")
        conn.commit()
        print("✅ Đã thêm cột 'phone' và 'address' vào Database!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'phone' hoặc 'address' đã tồn tại.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

def add_status_column():
    """Thêm cột status vào bảng candidates nếu chưa có."""
    conn = get_connection()
    c = conn.cursor()
    
    # Kiểm tra cột status đã tồn tại chưa
    c.execute("PRAGMA table_info(candidates)")
    columns = [row[1] for row in c.fetchall()]
    
    if 'status' in columns:
        print("✅ Cột 'status' đã tồn tại, không cần thêm.")
    else:
        c.execute("ALTER TABLE candidates ADD COLUMN status TEXT DEFAULT 'Mới'")
        conn.commit()
        print("✅ Đã thêm cột 'status' với giá trị mặc định 'Mới'.")
    
    conn.close()


def create_job_orders_table():
    """Tạo bảng đơn hàng tuyển dụng nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS job_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            company TEXT,
            location TEXT,
            industry TEXT,
            visa_type TEXT,
            salary TEXT,
            quota INTEGER DEFAULT 0,
            hired_count INTEGER DEFAULT 0,
            status TEXT DEFAULT 'Đang tuyển',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'job_orders' đã sẵn sàng!")


def create_applications_table():
    """Tạo bảng ứng tuyển (liên kết ứng viên và đơn hàng)"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS applications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER,
            job_order_id INTEGER,
            status TEXT DEFAULT 'Mới',
            applied_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            interview_date TIMESTAMP,
            result TEXT,
            note TEXT,
            FOREIGN KEY (candidate_id) REFERENCES candidates(id),
            FOREIGN KEY (job_order_id) REFERENCES job_orders(id)
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'applications' đã sẵn sàng!")


def hash_password(password):
    """Mã hóa mật khẩu bằng SHA-256"""
    return hashlib.sha256(password.encode()).hexdigest()

def create_users_table():
    """Tạo bảng người dùng nếu chưa có"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            full_name TEXT,
            role TEXT DEFAULT 'hr', -- 'admin', 'manager', 'sale', 'hr'
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    
    # Tạo tài khoản Admin mặc định nếu chưa có
    c.execute("SELECT id FROM users WHERE username = 'admin'")
    if not c.fetchone():
        admin_pass = hash_password("admin123") # Mật khẩu mặc định
        c.execute("INSERT INTO users (username, password, full_name, role) VALUES (?, ?, ?, ?)",
                  ("admin", admin_pass, "Quản trị viên", "admin"))
        conn.commit()
        print("✅ Đã tạo tài khoản Admin mặc định (admin / admin123)")
    
    conn.close()
    print("✅ Bảng 'users' đã sẵn sàng!")

def create_settings_table():
    """Tạo bảng cấu hình hệ thống"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    # Thêm các cấu hình mặc định nếu chưa có
    default_settings = {
        "ai_api_key": "",
        "ai_model": "gpt-3.5-turbo",
        "ai_prompt": "Hãy đọc bài đăng tuyển dụng sau và trích xuất thông tin: Visa, Ngành nghề, Địa điểm, Trình độ tiếng Nhật.",
        "hot_threshold": "N3"
    }
    for key, value in default_settings.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()
    print("✅ Bảng 'settings' đã sẵn sàng!")

def add_is_active_column():
    """Thêm cột is_active để khóa/mở tài khoản"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE users ADD COLUMN is_active INTEGER DEFAULT 1;")
        conn.commit()
        print("✅ Đã thêm cột 'is_active' vào bảng users!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'is_active' đã tồn tại.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

def create_automation_rules_table():
    """Tạo bảng quy tắc tự động hóa"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS automation_rules (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            rule_name TEXT NOT NULL,
            trigger_event TEXT NOT NULL,
            action_type TEXT NOT NULL,
            action_content TEXT,
            is_active INTEGER DEFAULT 1
        )
    ''')
    
    # Thêm vài quy tắc mẫu nếu bảng trống
    c.execute("SELECT COUNT(*) FROM automation_rules")
    if c.fetchone()[0] == 0:
        sample_rules = [
            ("Chúc mừng trúng tuyển", "status_changed_to_hired", "send_email", "Chúc mừng bạn đã trúng tuyển! Vui lòng chuẩn bị hồ sơ."),
            ("Nhắc lịch phỏng vấn", "appointment_created", "send_zalo", "Bạn có lịch phỏng vấn vào ngày mai. Vui lòng đến đúng giờ."),
            ("Nhắc liên hệ ứng viên", "no_contact_3_days", "send_notification", "Ứng viên này chưa được liên hệ trong 3 ngày.")
        ]
        c.executemany("INSERT INTO automation_rules (rule_name, trigger_event, action_type, action_content) VALUES (?, ?, ?, ?)", sample_rules)
    
    conn.commit()
    conn.close()
    print("✅ Bảng 'automation_rules' đã sẵn sàng!")

def create_settings_table():
    """Tạo bảng cấu hình hệ thống"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    ''')
    # Thêm các cấu hình mặc định nếu chưa có
    default_settings = {
        # Cấu hình AI (đã có)
        "ai_api_key": "",
        "ai_model": "gpt-3.5-turbo",
        "ai_prompt": "Hãy đọc bài đăng tuyển dụng sau và trích xuất thông tin: Visa, Ngành nghề, Địa điểm, Trình độ tiếng Nhật.",
        "hot_threshold": "N3",
        
        # CẤU HÌNH HỆ THỐNG MỚI:
        "company_name": "HelloJob CRM",
        "company_logo": "/logo/logo%20fb.png",
        "contact_email": "contact@hellojob.vn",
        "contact_phone": "0123456789",
        "smtp_server": "smtp.gmail.com",
        "smtp_port": "587",
        "smtp_username": "",
        "smtp_password": ""
    }
    for key, value in default_settings.items():
        c.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)", (key, value))
    conn.commit()
    conn.close()
    print("✅ Bảng 'settings' đã sẵn sàng!")

def create_tasks_table():
    """Tạo bảng công việc (Tasks)"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS tasks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            sale_name TEXT NOT NULL,
            title TEXT NOT NULL,
            description TEXT,
            due_date TIMESTAMP,
            status TEXT DEFAULT 'Chưa xong',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'tasks' đã sẵn sàng!")

def create_notifications_table():
    """Tạo bảng thông báo"""
    conn = get_connection()
    c = conn.cursor()
    c.execute('''
        CREATE TABLE IF NOT EXISTS notifications (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT,
            is_read INTEGER DEFAULT 0,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        )
    ''')
    conn.commit()
    conn.close()
    print("✅ Bảng 'notifications' đã sẵn sàng!")

def add_email_column():
    """Thêm cột email vào bảng users"""
    conn = get_connection()
    c = conn.cursor()
    try:
        c.execute("ALTER TABLE users ADD COLUMN email TEXT DEFAULT '';")
        conn.commit()
        print("✅ Đã thêm cột 'email' vào bảng users!")
    except sqlite3.OperationalError as e:
        if "duplicate column name" in str(e):
            print("ℹ️ Cột 'email' đã tồn tại.")
        else:
            print(f"❌ Lỗi: {e}")
    finally:
        conn.close()

def create_notification(user_name, title, content):
    """Tạo một thông báo mới cho người dùng"""
    try:
        conn = get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO notifications (user_name, title, content)
            VALUES (?, ?, ?)
        """, (user_name, title, content))
        conn.commit()
        conn.close()
        print(f"✅ Đã tạo thông báo cho {user_name}: {title}")
        return True
    except Exception as e:
        print(f"❌ Lỗi tạo thông báo: {e}")
        return False

def create_interviews_table():
    conn = get_connection()
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS interviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            candidate_id INTEGER NOT NULL,
            interviewer_id INTEGER NOT NULL,
            title TEXT,
            start_time TEXT NOT NULL,
            end_time TEXT NOT NULL,
            status TEXT DEFAULT 'scheduled',
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            UNIQUE (interviewer_id, start_time) 
        )
    """)
    conn.commit()
    conn.close()

if __name__ == "__main__":
    test_connection()
    add_status_column_if_not_exists()
    add_notes_column_if_not_exists()
    add_assigned_column_if_not_exists()  
    add_created_at_column()
    create_interaction_log_table()
    create_appointments_table()
    add_contact_columns_if_not_exists()
    create_users_table()
    create_job_orders_table()
    create_applications_table()
    create_settings_table()
    create_automation_rules_table()
    create_notifications_table()
    add_is_active_column()  
    add_email_column()
    create_tasks_table()
    create_interviews_table() 

    print("\n--- Test cập nhật trạng thái ---")
    update_status(1, "Đã liên hệ")
    print("✅ Đã chạy test update_status thành công!")