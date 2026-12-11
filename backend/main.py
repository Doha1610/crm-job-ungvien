from fastapi import FastAPI, Request, Query
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from datetime import datetime, timedelta
import os
import sys
import hashlib
import shutil
from fastapi.responses import FileResponse, StreamingResponse
import io

# Thêm thư mục backend vào path để import database
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
import database

# Import Elasticsearch Client (SỬA LẠI ĐƯỜNG DẪN)
from config.elaticsearch import get_es_client

# Khởi tạo kết nối (có try-catch để tránh treo server nếu mất mạng)
try:
    es = get_es_client()
    if es:
        info = es.info()
        print(f"✅ Đã kết nối Elasticsearch. Phiên bản: {info['version']['number']}")
    else:
        print("⚠️ Không thể kết nối Elasticsearch, các tính năng tìm kiếm nâng cao sẽ không hoạt động.")
except Exception as e:
    print(f"⚠️ Lỗi khởi tạo Elasticsearch: {e}")
    es = None

app = FastAPI(title="CRM Job API")

# Đường dẫn tới thư mục frontend
FRONTEND_DIR = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "frontend")
HR_DIR = os.path.join(FRONTEND_DIR, "hr") # Đường dẫn tới thư mục HR

# ==========================================
# CẤU HÌNH PHỤC VỤ FILE TĨNH (CSS, JS)
# ==========================================
app.mount("/css", StaticFiles(directory=os.path.join(FRONTEND_DIR, "css")), name="css")
app.mount("/js", StaticFiles(directory=os.path.join(FRONTEND_DIR, "js")), name="js")

# Phục vụ file ảnh từ thư mục gốc
ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app.mount("/logo", StaticFiles(directory=ROOT_DIR), name="logo")

# Cấu hình template HTML (TRỎ VÀO THƯ MỤC HR)
templates = Jinja2Templates(directory=HR_DIR)
admin_templates = Jinja2Templates(directory=os.path.join(FRONTEND_DIR, "admin"))

# ==========================================
# CÁC API (BACKEND)
# ==========================================

@app.get("/api/candidates")
def get_candidates(
    visa: str = Query(None), 
    location: str = Query(None), 
    keyword: str = Query(None),
    time_range: str = Query("all")
):
    """API lấy danh sách ứng viên (có bộ lọc thời gian)"""
    conn = database.get_connection()
    c = conn.cursor()
    
    query = "SELECT id, nguoi_gui, visa_mong_muon, nganh_nghe, dia_diem, status, assigned_to, created_at, phone, address FROM candidates WHERE 1=1"
    params = []
    
    if time_range == "this_month":
        now = datetime.now()
        start_of_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        query += " AND created_at >= ?"
        params.append(start_of_month.strftime('%Y-%m-%d %H:%M:%S'))
        
    elif time_range == "last_month":
        now = datetime.now()
        first_of_this_month = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        last_month_end = first_of_this_month - timedelta(days=1)
        last_month_start = last_month_end.replace(day=1)
        query += " AND created_at >= ? AND created_at <= ?"
        params.append(last_month_start.strftime('%Y-%m-%d %H:%M:%S'))
        params.append(last_month_end.strftime('%Y-%m-%d %H:%M:%S'))
        
    elif time_range == "this_year":
        now = datetime.now()
        start_of_year = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
        query += " AND created_at >= ?"
        params.append(start_of_year.strftime('%Y-%m-%d %H:%M:%S'))
    
    if visa and visa != "Tất cả":
        query += " AND visa_mong_muon = ?"
        params.append(visa)
    if location and location != "Tất cả":
        query += " AND dia_diem = ?"
        params.append(location)
    if keyword:
        query += " AND raw_content LIKE ?"
        params.append(f"%{keyword}%")
        
    query += " ORDER BY id DESC"
    
    c.execute(query, params)
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}


@app.get("/api/candidate/{candidate_id}")
def get_candidate_detail(candidate_id: int):
    """API lấy chi tiết một ứng viên theo ID"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM candidates WHERE id = ?", (candidate_id,))
    columns = [column[0] for column in c.description]
    row = c.fetchone()
    conn.close()
    
    if row:
        return {"data": dict(zip(columns, row))}
    return {"error": "Không tìm thấy ứng viên"}


class StatusUpdate(BaseModel):
    candidate_id: int
    new_status: str

@app.post("/api/update-status")
def update_status_api(payload: StatusUpdate):
    """API cập nhật trạng thái ứng viên"""
    database.update_status(payload.candidate_id, payload.new_status)
    try:
        database.log_interaction(payload.candidate_id, "Đổi trạng thái", "Cũ", payload.new_status)
    except Exception:
        pass
    return {"status": "success", "message": "Cập nhật thành công"}

@app.get("/api/appointments")
def get_appointments():
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.id, a.title, a.appointment_date, a.note, a.status, a.candidate_id, c.nguoi_gui 
        FROM appointments a
        LEFT JOIN candidates c ON a.candidate_id = c.id
        ORDER BY a.appointment_date ASC
    """)
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class NewAppointment(BaseModel):
    candidate_id: int
    title: str
    appointment_date: str
    note: str = None

@app.post("/api/add-appointment")
def add_appointment(payload: NewAppointment):
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO appointments (candidate_id, title, appointment_date, note)
            VALUES (?, ?, ?, ?)
        """, (payload.candidate_id, payload.title, payload.appointment_date, payload.note))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Thêm lịch hẹn thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ==========================================
# API QUẢN LÝ ĐƠN HÀNG (JOB ORDERS)
# ==========================================

@app.get("/api/job-orders")
def get_job_orders():
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM job_orders ORDER BY id DESC")
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class NewJobOrder(BaseModel):
    title: str
    company: str = None
    location: str = None
    industry: str = None
    visa_type: str = None
    salary: str = None
    quota: int = 0

@app.post("/api/add-job-order")
def add_job_order(payload: NewJobOrder):
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO job_orders (title, company, location, industry, visa_type, salary, quota)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (payload.title, payload.company, payload.location, payload.industry, payload.visa_type, payload.salary, payload.quota))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Thêm đơn hàng thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.delete("/api/admin/delete-job-order/{job_id}")
def delete_job_order(job_id: int):
    """Xóa đơn hàng (chỉ Admin)"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("DELETE FROM job_orders WHERE id = ?", (job_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Xóa đơn hàng thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
# ==========================================
# CÁC ROUTE TRẢ VỀ GIAO DIỆN HTML (HR)
# ==========================================

@app.get("/", response_class=HTMLResponse)
def read_landing_page(request: Request):
    # Trỏ về trang landing.html ở gốc frontend
    root_templates = Jinja2Templates(directory=FRONTEND_DIR)
    return root_templates.TemplateResponse(request=request, name="landing.html", context={})

@app.get("/hr/", response_class=HTMLResponse)
def read_hr_dashboard(request: Request):
    return templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/hr/candidates", response_class=HTMLResponse)
def read_candidates_page(request: Request):
    return templates.TemplateResponse(request=request, name="candidates.html", context={})

@app.get("/hr/kanban", response_class=HTMLResponse)
def read_kanban_page(request: Request):
    return templates.TemplateResponse(request=request, name="kanban.html", context={})

@app.get("/hr/reports", response_class=HTMLResponse)
def read_reports_page(request: Request):
    return templates.TemplateResponse(request=request, name="reports.html", context={})

@app.get("/hr/calendar", response_class=HTMLResponse)
def read_calendar_page(request: Request):
    return templates.TemplateResponse(request=request, name="calendar.html", context={})

@app.get("/hr/job_orders", response_class=HTMLResponse)
def read_job_orders_page(request: Request):
    return templates.TemplateResponse(request=request, name="job_orders.html", context={})

# API lấy lịch sử tương tác
@app.get("/api/interactions/{candidate_id}")
def get_interactions(candidate_id: int):
    conn = database.get_connection()
    df = database.get_interaction_history(candidate_id)
    conn.close()
    if df.empty:
        return {"data": []}
    df['created_at'] = df['created_at'].astype(str)
    return {"data": df.to_dict(orient='records')}

class NoteUpdate(BaseModel):
    candidate_id: int
    note_content: str

@app.post("/api/add-note")
def add_note(payload: NoteUpdate):
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE candidates SET notes = ? WHERE id = ?", (payload.note_content, payload.candidate_id))
        conn.commit()
        conn.close()
        database.log_interaction(payload.candidate_id, "Thêm ghi chú", "", payload.note_content[:50] + "...")
        return {"status": "success"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

class NewCandidate(BaseModel):
    nguoi_gui: str
    visa_mong_muon: str = None
    nganh_nghe: str = None
    dia_diem: str = None
    trinh_do_tieng_nhat: str = None
    gioi_tinh: str = None
    raw_content: str = None
    url_bai_viet: str = None
    phone: str = None
    address: str = None

@app.post("/api/admin/auto-assign-all")
def auto_assign_all():
    """Tự động phân công lại TOÀN BỘ ứng viên chưa có người phụ trách"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Lấy danh sách Sale
        c.execute("SELECT full_name FROM users WHERE role = 'sale' AND is_active = 1 ORDER BY id")
        sales = [row[0] for row in c.fetchall()]
        
        if not sales:
            return {"status": "error", "message": "Không có Sale nào để phân công!"}
        
        # Lấy danh sách ứng viên chưa được phân công
        c.execute("SELECT id FROM candidates WHERE assigned_to IS NULL OR assigned_to = ''")
        unassigned = [row[0] for row in c.fetchall()]
        
        if not unassigned:
            return {"status": "success", "message": "Không có ứng viên nào cần phân công."}
        
        # Chia đều
        for idx, cand_id in enumerate(unassigned):
            sale_name = sales[idx % len(sales)]
            c.execute("UPDATE candidates SET assigned_to = ? WHERE id = ?", (sale_name, cand_id))
        
        conn.commit()
        conn.close()
        return {"status": "success", "message": f"Đã phân công {len(unassigned)} ứng viên cho {len(sales)} Sale."}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/add-candidate")
def add_candidate(payload: NewCandidate):
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # ... (code INSERT) ...
        new_id = c.lastrowid
        conn.commit()
        conn.close()
        
        # TỰ ĐỘNG PHÂN CÔNG CHO SALE
        auto_assign_candidate(new_id)
        
        # Đồng bộ lên Elasticsearch (nếu có)
        # ...
        
        try:
            database.log_interaction(new_id, "Tạo mới", "", "Thêm ứng viên thủ công")
        except:
            pass
        return {"status": "success", "message": "Thêm thành công", "id": new_id}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ==========================================
# API QUẢN LÝ ỨNG TUYỂN (APPLICATIONS)
# ==========================================

@app.get("/api/applications/{job_order_id}")
def get_applications_by_job(job_order_id: int):
    """Lấy danh sách ứng viên đã ứng tuyển vào một đơn hàng"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.id, a.candidate_id, a.status, a.applied_date, a.result, a.note,
               c.nguoi_gui, c.dia_diem, c.nganh_nghe
        FROM applications a
        JOIN candidates c ON a.candidate_id = c.id
        WHERE a.job_order_id = ?
        ORDER BY a.applied_date DESC
    """, (job_order_id,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class NewApplication(BaseModel):
    candidate_id: int
    job_order_id: int
    note: str = None

@app.post("/api/add-application")
def add_application(payload: NewApplication):
    """Gán ứng viên vào đơn hàng"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Kiểm tra xem đã ứng tuyển chưa (tránh trùng lặp)
        c.execute("SELECT id FROM applications WHERE candidate_id = ? AND job_order_id = ?", 
                  (payload.candidate_id, payload.job_order_id))
        if c.fetchone():
            conn.close()
            return {"status": "error", "message": "Ứng viên này đã ứng tuyển vào đơn hàng này rồi!"}
        
        c.execute("""
            INSERT INTO applications (candidate_id, job_order_id, note)
            VALUES (?, ?, ?)
        """, (payload.candidate_id, payload.job_order_id, payload.note))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Gán ứng viên vào đơn hàng thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}



class LoginRequest(BaseModel):
    username: str
    password: str

@app.post("/api/login")
def login(payload: LoginRequest):
    conn = database.get_connection()
    c = conn.cursor()
    
    # Mã hóa mật khẩu để so sánh
    hashed_pass = hashlib.sha256(payload.password.encode()).hexdigest()
    
    c.execute("SELECT id, username, full_name, role FROM users WHERE username = ? AND password = ?", 
              (payload.username, hashed_pass))
    user = c.fetchone()
    conn.close()
    
    if user:
        return {
            "status": "success",
            "data": {
                "id": user[0],
                "username": user[1],
                "full_name": user[2],
                "role": user[3]
            }
        }
    else:
        return {"status": "error", "message": "Tên đăng nhập hoặc mật khẩu không đúng!"}

@app.get("/login", response_class=HTMLResponse)
def read_login_page(request: Request):
    return admin_templates.TemplateResponse(request=request, name="login.html", context={})

@app.get("/admin/", response_class=HTMLResponse)
def read_admin_dashboard(request: Request):
    # Tạm thời trả về trang login nếu chưa có dashboard, hoặc tạo file index.html trong admin/
    return admin_templates.TemplateResponse(request=request, name="index.html", context={})

class RegisterRequest(BaseModel):
    username: str
    password: str
    full_name: str
    role: str = "hr" # Mặc định là HR nếu không truyền

@app.post("/api/register")
def register(payload: RegisterRequest):
    """API đăng ký tài khoản mới"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Kiểm tra username đã tồn tại chưa
        c.execute("SELECT id FROM users WHERE username = ?", (payload.username,))
        if c.fetchone():
            conn.close()
            return {"status": "error", "message": "Tên đăng nhập đã tồn tại!"}
        
        # Mã hóa mật khẩu
        hashed_pass = database.hash_password(payload.password)
        
        # Thêm user mới
        c.execute("""
            INSERT INTO users (username, password, full_name, role)
            VALUES (?, ?, ?, ?)
        """, (payload.username, hashed_pass, payload.full_name, payload.role))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Đăng ký tài khoản thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
# ==========================================
# API THỐNG KÊ CHO ADMIN
# ==========================================

@app.get("/api/admin/stats")
def get_admin_stats():
    conn = database.get_connection()
    c = conn.cursor()
    
    # 1. Tổng số ứng viên
    c.execute("SELECT COUNT(*) FROM candidates")
    total_candidates = c.fetchone()[0]
    
    # 2. Tổng số đơn hàng
    c.execute("SELECT COUNT(*) FROM job_orders")
    total_jobs = c.fetchone()[0]
    
    # 3. Tổng số nhân sự (users)
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]
    
    # 4. Số lượng đã tuyển (trạng thái 'Đã tuyển')
    c.execute("SELECT COUNT(*) FROM candidates WHERE status = 'Đã tuyển'")
    total_hired = c.fetchone()[0]
    
    # 5. Thống kê trạng thái ứng viên (để vẽ biểu đồ)
    c.execute("SELECT status, COUNT(*) FROM candidates GROUP BY status")
    status_counts = dict(c.fetchall())
    
    # 6. Thống kê đơn hàng theo địa điểm (để vẽ biểu đồ)
    c.execute("SELECT location, COUNT(*) FROM job_orders GROUP BY location")
    job_counts = dict(c.fetchall())
    
    conn.close()
    
    return {
        "total_candidates": total_candidates,
        "total_jobs": total_jobs,
        "total_users": total_users,
        "total_hired": total_hired,
        "status_counts": status_counts,
        "job_counts": job_counts
    }

# ==========================================
# API QUẢN LÝ NHÂN SỰ (USERS)
# ==========================================

class NewUser(BaseModel):
    username: str
    password: str
    email: str = None
    full_name: str
    role: str

@app.post("/api/admin/add-user")
def add_user(payload: NewUser):
    """Thêm người dùng mới"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Kiểm tra username đã tồn tại chưa
        c.execute("SELECT id FROM users WHERE username = ?", (payload.username,))
        if c.fetchone():
            conn.close()
            return {"status": "error", "message": "Tên đăng nhập đã tồn tại!"}
        
        # Mã hóa mật khẩu
        hashed_pass = database.hash_password(payload.password)
        
        # Thêm user mới (bao gồm email)
        c.execute("""
            INSERT INTO users (username, password, email, full_name, role)
            VALUES (?, ?, ?, ?, ?)
        """, (payload.username, hashed_pass, payload.email, payload.full_name, payload.role))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Thêm người dùng thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
    
# Thêm vào main.py (dưới API /api/admin/delete-user)

class AssignRequest(BaseModel):
    candidate_id: int
    user_id: int  # ID của nhân viên được gán

    
# API lấy danh sách tất cả ứng viên (dành riêng cho Admin)
@app.get("/api/admin/all-candidates")
def get_all_candidates_for_admin():
    """Lấy danh sách tất cả ứng viên để phân công"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT id, nguoi_gui, visa_mong_muon, dia_diem, status, assigned_to FROM candidates ORDER BY id DESC")
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

def auto_assign_candidate(candidate_id):
    """
    Tự động phân chia ứng viên cho Sale theo vòng tròn (Round Robin).
    Chỉ chia cho các tài khoản có role='sale' và is_active=1.
    """
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Lấy danh sách Sale đang hoạt động
        c.execute("SELECT id, full_name FROM users WHERE role = 'sale' ORDER BY id")

        sales = c.fetchall()
        
        if not sales:
            print("⚠️ Không có Sale nào đang hoạt động để phân công.")
            conn.close()
            return None
        
        # Tính toán Sale được nhận (Round Robin)
        sale_index = candidate_id % len(sales)
        assigned_sale = sales[sale_index]
        sale_name = assigned_sale[1]  # full_name
        
        # Cập nhật cột assigned_to
        c.execute("UPDATE candidates SET assigned_to = ? WHERE id = ?", (sale_name, candidate_id))
        conn.commit()
        conn.close()
        
        print(f"✅ Đã tự động phân công ứng viên #{candidate_id} cho Sale: {sale_name}")
        return sale_name
    except Exception as e:
        print(f"❌ Lỗi tự động phân công: {e}")
        return None

# ==========================================
# API BÁO CÁO & THỐNG KÊ CHO ADMIN
# ==========================================

@app.get("/api/admin/reports")
def get_admin_reports():
    """Lấy dữ liệu thống kê cho báo cáo Admin"""
    conn = database.get_connection()
    c = conn.cursor()
    
    # 1. Thống kê hiệu suất nhân viên (số ứng viên được gán)
    c.execute("""
        SELECT u.full_name, u.role, COUNT(c.id) as total_assigned
        FROM users u
        LEFT JOIN candidates c ON u.full_name = c.assigned_to
        GROUP BY u.id
        ORDER BY total_assigned DESC
    """)
    staff_performance = [{"name": row[0], "role": row[1], "total": row[2]} for row in c.fetchall()]
    
    # 2. Thống kê trạng thái ứng viên (Pie chart)
    c.execute("SELECT status, COUNT(*) FROM candidates GROUP BY status")
    status_counts = dict(c.fetchall())
    
    # 3. Thống kê đơn hàng theo địa điểm (Bar chart)
    c.execute("SELECT location, COUNT(*) FROM job_orders GROUP BY location")
    job_counts = dict(c.fetchall())
    
    # 4. Tỷ lệ chuyển đổi (Conversion Rate)
    c.execute("SELECT COUNT(*) FROM candidates")
    total_candidates = c.fetchone()[0]
    c.execute("SELECT COUNT(*) FROM candidates WHERE status = 'Đã tuyển'")
    total_hired = c.fetchone()[0]
    conversion_rate = (total_hired / total_candidates * 100) if total_candidates > 0 else 0
    
    conn.close()
    
    return {
        "staff_performance": staff_performance,
        "status_counts": status_counts,
        "job_counts": job_counts,
        "conversion_rate": round(conversion_rate, 1)
    }
# ==========================================
# API CẤU HÌNH AI (AI MANAGEMENT)
# ==========================================

@app.get("/api/admin/settings")
def get_settings():
    """Lấy tất cả cấu hình"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT key, value FROM settings")
    results = dict(c.fetchall())
    conn.close()
    return {"data": results}

class UpdateSettingsRequest(BaseModel):
    ai_api_key: str = None
    ai_model: str = None
    ai_prompt: str = None
    hot_threshold: str = None

@app.post("/api/admin/update-settings")
def update_settings(payload: UpdateSettingsRequest):
    """Cập nhật cấu hình AI"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        if payload.ai_api_key is not None:
            c.execute("UPDATE settings SET value = ? WHERE key = 'ai_api_key'", (payload.ai_api_key,))
        if payload.ai_model is not None:
            c.execute("UPDATE settings SET value = ? WHERE key = 'ai_model'", (payload.ai_model,))
        if payload.ai_prompt is not None:
            c.execute("UPDATE settings SET value = ? WHERE key = 'ai_prompt'", (payload.ai_prompt,))
        if payload.hot_threshold is not None:
            c.execute("UPDATE settings SET value = ? WHERE key = 'hot_threshold'", (payload.hot_threshold,))
        
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật cấu hình thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ==========================================
# API AUTOMATION (TỰ ĐỘNG HÓA)
# ==========================================

@app.get("/api/admin/automation-rules")
def get_automation_rules():
    """Lấy danh sách quy tắc tự động hóa"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM automation_rules ORDER BY id DESC")
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class NewAutomationRule(BaseModel):
    rule_name: str
    trigger_event: str
    action_type: str
    action_content: str = None

# ==========================================
# API QUẢN LÝ DỮ LIỆU (DATA MANAGEMENT)
# ==========================================

@app.get("/api/admin/backup-database")
def backup_database():
    """Tải xuống file Database (Backup)"""
    try:
        # Đường dẫn file database (lấy từ database.py)
        db_path = database.DB_PATH
        
        # Tạo tên file backup có ngày giờ
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_filename = f"backup_hellojob_{timestamp}.db"
        
        # Trả về file để tải xuống
        return FileResponse(
            path=db_path,
            filename=backup_filename,
            media_type="application/octet-stream"
        )
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/api/admin/export-candidates-csv")
def export_candidates_csv():
    """Xuất danh sách ứng viên ra file CSV"""
    try:
        conn = database.get_connection()
        df = pd.read_sql_query("SELECT * FROM candidates", conn)
        conn.close()
        
        # Chuyển DataFrame thành CSV (dùng utf-8-sig để Excel không bị lỗi font)
        csv_buffer = io.StringIO()
        df.to_csv(csv_buffer, index=False, encoding='utf-8-sig')
        csv_buffer.seek(0)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        return StreamingResponse(
            iter([csv_buffer.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f"attachment; filename=ungvien_{timestamp}.csv"}
        )
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ==========================================
# API CẤU HÌNH HỆ THỐNG (SETTINGS)
# ==========================================

@app.get("/api/admin/system-settings")
def get_system_settings():
    """Lấy cấu hình hệ thống (không bao gồm AI)"""
    conn = database.get_connection()
    c = conn.cursor()
    keys = ['company_name', 'company_logo', 'contact_email', 'contact_phone', 
            'smtp_server', 'smtp_port', 'smtp_username', 'smtp_password']
    placeholders = ','.join(['?'] * len(keys))
    c.execute(f"SELECT key, value FROM settings WHERE key IN ({placeholders})", keys)
    results = dict(c.fetchall())
    conn.close()
    return {"data": results}

# ==========================================
# API DÀNH RIÊNG CHO SALE
# ==========================================

@app.get("/api/sale/my-leads")
def get_my_leads(sale_name: str = Query(...)):
    """Lấy danh sách Lead được phân công cho một Sale cụ thể"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT id, nguoi_gui, visa_mong_muon, nganh_nghe, dia_diem, status, assigned_to, phone, created_at
        FROM candidates
        WHERE assigned_to = ?
        ORDER BY id DESC
    """, (sale_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

@app.get("/api/sale/stats")
def get_sale_stats(sale_name: str = Query(...)):
    """Lấy thống kê công việc của Sale"""
    conn = database.get_connection()
    c = conn.cursor()
    
    # Tổng Lead được giao
    c.execute("SELECT COUNT(*) FROM candidates WHERE assigned_to = ?", (sale_name,))
    total_leads = c.fetchone()[0]
    
    # Số Lead chưa liên hệ (trạng thái 'Mới')
    c.execute("SELECT COUNT(*) FROM candidates WHERE assigned_to = ? AND status = 'Mới'", (sale_name,))
    new_leads = c.fetchone()[0]
    
    # Số Lead đang tư vấn (trạng thái 'Đã liên hệ')
    c.execute("SELECT COUNT(*) FROM candidates WHERE assigned_to = ? AND status = 'Đã liên hệ'", (sale_name,))
    contacted_leads = c.fetchone()[0]
    
    # Số Lead đã tuyển
    c.execute("SELECT COUNT(*) FROM candidates WHERE assigned_to = ? AND status = 'Đã tuyển'", (sale_name,))
    hired_leads = c.fetchone()[0]
    
    # Lịch hẹn hôm nay
    today = datetime.now().strftime('%Y-%m-%d')
    c.execute("""
        SELECT COUNT(*) FROM appointments a
        JOIN candidates c ON a.candidate_id = c.id
        WHERE c.assigned_to = ? AND DATE(a.appointment_date) = ?
    """, (sale_name, today))
    today_appointments = c.fetchone()[0]
    
    conn.close()
    
    return {
        "total_leads": total_leads,
        "new_leads": new_leads,
        "contacted_leads": contacted_leads,
        "hired_leads": hired_leads,
        "today_appointments": today_appointments
    }

class UpdateSystemSettingsRequest(BaseModel):
    company_name: str = None
    contact_email: str = None
    contact_phone: str = None
    smtp_server: str = None
    smtp_port: str = None
    smtp_username: str = None
    smtp_password: str = None

@app.get("/api/sale/appointments")
def get_sale_appointments(sale_name: str = Query(...)):
    """Lấy danh sách lịch hẹn của một Sale cụ thể"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT a.id, a.title, a.appointment_date, a.note, a.status, a.candidate_id, c.nguoi_gui 
        FROM appointments a
        JOIN candidates c ON a.candidate_id = c.id
        WHERE c.assigned_to = ?
        ORDER BY a.appointment_date ASC
    """, (sale_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

# ==========================================
# API CÔNG VIỆC (TASKS) CHO SALE
# ==========================================

@app.get("/api/sale/tasks")
def get_sale_tasks(sale_name: str = Query(...)):
    """Lấy danh sách công việc của Sale"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM tasks WHERE sale_name = ? ORDER BY due_date ASC", (sale_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class NewTask(BaseModel):
    sale_name: str
    title: str
    description: str = None
    due_date: str = None

@app.get("/api/sale/history")
def get_sale_history(sale_name: str = Query(...)):
    """Lấy lịch sử tương tác của tất cả ứng viên do Sale phụ trách"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT i.id, i.candidate_id, i.action, i.old_value, i.new_value, i.created_at,
               c.nguoi_gui
        FROM interaction_log i
        JOIN candidates c ON i.candidate_id = c.id
        WHERE c.assigned_to = ?
        ORDER BY i.created_at DESC
    """, (sale_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

# ==========================================
# API TÌM KIẾM TRÊN ELASTICSEARCH CHO SALE
# ==========================================
@app.get("/api/sale/es-candidates")
def get_sale_es_candidates(keyword: str = Query(None)):
    if not es:
        return {"status": "error", "message": "Elasticsearch chưa kết nối!"}
    
    try:
        if keyword:
            query = {"query": {"match": {"raw_content": keyword}}}
        else:
            query = {"query": {"match_all": {}}}
        
        response = es.search(index="candidates", body=query, size=100)
        
        # IN RA SỐ LƯỢNG ĐỂ DEBUG
        print(f"🔍 Tìm thấy {len(response['hits']['hits'])} kết quả từ ES.")
        
        results = [hit["_source"] for hit in response["hits"]["hits"]]
        return {"data": results}
    except Exception as e:
        print(f"❌ Lỗi ES: {e}")
        return {"status": "error", "message": str(e)}

@app.post("/api/admin/sync-es-to-sqlite")
def sync_es_to_sqlite():
    """
    Kéo toàn bộ dữ liệu ứng viên từ Elasticsearch về SQLite.
    Sau đó tự động chia đều cho các Sale.
    """
    if not es:
        return {"status": "error", "message": "Elasticsearch chưa kết nối!"}
    
    try:
        # 1. Lấy toàn bộ dữ liệu từ Elasticsearch (tối đa 1000 bản ghi)
        response = es.search(index="candidates", body={"query": {"match_all": {}}}, size=1000)
        hits = response['hits']['hits']
        
        if not hits:
            return {"status": "success", "message": "Không có dữ liệu mới trên Elasticsearch."}
        
        conn = database.get_connection()
        c = conn.cursor()
        
        # 2. Lấy danh sách Sale đang hoạt động
        c.execute("SELECT full_name FROM users WHERE role = 'sale' ORDER BY id")

        sales = [row[0] for row in c.fetchall()]
        
        if not sales:
            conn.close()
            return {"status": "error", "message": "Không có Sale nào đang hoạt động để phân công!"}
        
        synced_count = 0
        skipped_count = 0
        
        # 3. Duyệt từng bản ghi từ ES
        for hit in hits:
            data = hit['_source']
            
            # Kiểm tra xem đã có trong SQLite chưa (tránh trùng lặp)
            c.execute("SELECT id FROM candidates WHERE url_bai_viet = ?", (data.get('url_bai_viet', ''),))
            if c.fetchone():
                skipped_count += 1
                continue
            
            # 4. Tự động chia Sale (Round Robin)
            sale_index = synced_count % len(sales)
            sale_name = sales[sale_index]
            
            # 5. Lưu vào SQLite
            c.execute("""
                INSERT INTO candidates (
                    nguoi_gui, visa_mong_muon, nganh_nghe, dia_diem, 
                    trinh_do_tieng_nhat, raw_content, url_bai_viet, 
                    status, assigned_to
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, 'Mới', ?)
            """, (
                data.get('nguoi_gui', ''),
                data.get('visa_mong_muon', ''),
                data.get('nganh_nghe', ''),
                data.get('dia_diem', ''),
                data.get('trinh_do_tieng_nhat', ''),
                data.get('raw_content', ''),
                data.get('url_bai_viet', ''),
                sale_name
            ))
            synced_count += 1
        
        conn.commit()
        conn.close()
        
        return {
            "status": "success", 
            "message": f"Đã kéo {synced_count} ứng viên mới, bỏ qua {skipped_count} ứng viên trùng. Đã tự động chia cho {len(sales)} Sale."
        }
    except Exception as e:
        return {"status": "error", "message": str(e)}
# ==========================================
# API THÔNG BÁO (NOTIFICATIONS) CHO SALE
# ==========================================

@app.get("/api/sale/notifications")
def get_sale_notifications(user_name: str = Query(...)):
    """Lấy danh sách thông báo của Sale"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("SELECT * FROM notifications WHERE user_name = ? ORDER BY created_at DESC", (user_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

# ==========================================
# API TÀI KHOẢN CÁ NHÂN (PROFILE)
# ==========================================

class UpdateProfileRequest(BaseModel):
    username: str
    full_name: str
    current_password: str = None
    new_password: str = None

@app.post("/api/sale/update-profile")
def update_profile(payload: UpdateProfileRequest):
    """Cập nhật thông tin cá nhân và đổi mật khẩu"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # 1. Cập nhật họ tên
        c.execute("UPDATE users SET full_name = ? WHERE username = ?", (payload.full_name, payload.username))
        
        # 2. Nếu có yêu cầu đổi mật khẩu
        if payload.new_password:
            if not payload.current_password:
                conn.close()
                return {"status": "error", "message": "Vui lòng nhập mật khẩu hiện tại!"}
            
            # Kiểm tra mật khẩu cũ
            hashed_current = database.hash_password(payload.current_password)
            c.execute("SELECT id FROM users WHERE username = ? AND password = ?", (payload.username, hashed_current))
            if not c.fetchone():
                conn.close()
                return {"status": "error", "message": "Mật khẩu hiện tại không đúng!"}
            
            # Cập nhật mật khẩu mới
            hashed_new = database.hash_password(payload.new_password)
            c.execute("UPDATE users SET password = ? WHERE username = ?", (hashed_new, payload.username))
        
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật thông tin thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/sale/mark-notification-read/{notification_id}")
def mark_notification_read(notification_id: int):
    """Đánh dấu thông báo đã đọc"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notification_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Đã đánh dấu đã đọc"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/sale/add-task")
def add_task(payload: NewTask):
    """Thêm công việc mới"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO tasks (sale_name, title, description, due_date)
            VALUES (?, ?, ?, ?)
        """, (payload.sale_name, payload.title, payload.description, payload.due_date))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Thêm công việc thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/sale/toggle-task/{task_id}")
def toggle_task(task_id: int):
    """Đánh dấu hoàn thành / chưa hoàn thành"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT status FROM tasks WHERE id = ?", (task_id,))
        task = c.fetchone()
        if not task:
            conn.close()
            return {"status": "error", "message": "Không tìm thấy công việc!"}
        
        new_status = 'Đã xong' if task[0] == 'Chưa xong' else 'Chưa xong'
        c.execute("UPDATE tasks SET status = ? WHERE id = ?", (new_status, task_id))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.delete("/api/sale/delete-task/{task_id}")
def delete_task(task_id: int):
    """Xóa công việc"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("DELETE FROM tasks WHERE id = ?", (task_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Xóa công việc thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/admin/update-system-settings")
def update_system_settings(payload: UpdateSystemSettingsRequest):
    """Cập nhật cấu hình hệ thống"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        updates = [
            ('company_name', payload.company_name),
            ('contact_email', payload.contact_email),
            ('contact_phone', payload.contact_phone),
            ('smtp_server', payload.smtp_server),
            ('smtp_port', payload.smtp_port),
            ('smtp_username', payload.smtp_username),
            ('smtp_password', payload.smtp_password)
        ]
        
        for key, value in updates:
            if value is not None:
                c.execute("UPDATE settings SET value = ? WHERE key = ?", (value, key))
        
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật cấu hình hệ thống thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart

# ==========================================
# API GỬI EMAIL (SMTP)
# ==========================================

class SendEmailRequest(BaseModel):
    to_email: str
    subject: str
    body: str

@app.post("/api/admin/send-email")
def send_email(payload: SendEmailRequest):
    """Gửi email test (sử dụng cấu hình SMTP trong Settings)"""
    try:
        # 1. Lấy cấu hình SMTP từ Database
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT key, value FROM settings WHERE key IN ('smtp_server', 'smtp_port', 'smtp_username', 'smtp_password')")
        settings = dict(c.fetchall())
        conn.close()
        
        smtp_server = settings.get('smtp_server', 'smtp.gmail.com')
        smtp_port = int(settings.get('smtp_port', 587))
        smtp_username = settings.get('smtp_username', '')
        smtp_password = settings.get('smtp_password', '')
        
        if not smtp_username or not smtp_password:
            return {"status": "error", "message": "Chưa cấu hình tài khoản SMTP trong Cài đặt Hệ thống!"}
        
        # 2. Tạo nội dung email
        msg = MIMEMultipart()
        msg['From'] = smtp_username
        msg['To'] = payload.to_email
        msg['Subject'] = payload.subject
        msg.attach(MIMEText(payload.body, 'plain', 'utf-8'))
        
        # 3. Kết nối SMTP và gửi
        server = smtplib.SMTP(smtp_server, smtp_port)
        server.starttls()  # Bật bảo mật TLS
        server.login(smtp_username, smtp_password)
        server.send_message(msg)
        server.quit()
        
        return {"status": "success", "message": f"Đã gửi email thành công đến {payload.to_email}"}
    except Exception as e:
        return {"status": "error", "message": f"Lỗi gửi email: {str(e)}"}
    
@app.post("/api/admin/add-automation-rule")
def add_automation_rule(payload: NewAutomationRule):
    """Thêm quy tắc tự động hóa mới"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("""
            INSERT INTO automation_rules (rule_name, trigger_event, action_type, action_content)
            VALUES (?, ?, ?, ?)
        """, (payload.rule_name, payload.trigger_event, payload.action_type, payload.action_content))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Thêm quy tắc thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.delete("/api/admin/delete-automation-rule/{rule_id}")
def delete_automation_rule(rule_id: int):
    """Xóa quy tắc tự động hóa"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("DELETE FROM automation_rules WHERE id = ?", (rule_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Xóa quy tắc thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/admin/toggle-automation-rule/{rule_id}")
def toggle_automation_rule(rule_id: int):
    """Bật/tắt quy tắc tự động hóa"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("SELECT is_active FROM automation_rules WHERE id = ?", (rule_id,))
        rule = c.fetchone()
        if not rule:
            conn.close()
            return {"status": "error", "message": "Không tìm thấy quy tắc!"}
        
        new_status = 0 if rule[0] == 1 else 1
        c.execute("UPDATE automation_rules SET is_active = ? WHERE id = ?", (new_status, rule_id))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật trạng thái thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.get("/admin/leads", response_class=HTMLResponse)
def read_admin_leads(request: Request):
    return admin_templates.TemplateResponse(request=request, name="leads.html", context={})

@app.get("/api/admin/users")
def get_all_users():
    """Lấy danh sách tất cả người dùng"""
    conn = database.get_connection()
    c = conn.cursor()
    # THÊM is_active VÀO CÂU QUERY
    c.execute("SELECT id, username, full_name, role, is_active, created_at FROM users ORDER BY id DESC")
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

class ToggleStatusRequest(BaseModel):
    user_id: int
    is_active: bool

# ==========================================
# API THÔNG BÁO CHO ADMIN
# ==========================================

@app.get("/api/admin/notifications")
def get_admin_notifications(admin_name: str = Query("Quản trị viên")):
    """Lấy danh sách thông báo của Admin"""
    conn = database.get_connection()
    c = conn.cursor()
    c.execute("""
        SELECT id, title, content, is_read, created_at 
        FROM notifications 
        WHERE user_name = ? 
        ORDER BY created_at DESC 
        LIMIT 20
    """, (admin_name,))
    columns = [column[0] for column in c.description]
    results = [dict(zip(columns, row)) for row in c.fetchall()]
    conn.close()
    return {"data": results}

@app.post("/api/admin/mark-notification-read/{notif_id}")
def mark_notification_read(notif_id: int):
    """Đánh dấu thông báo đã đọc"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        c.execute("UPDATE notifications SET is_read = 1 WHERE id = ?", (notif_id,))
        conn.commit()
        conn.close()
        return {"status": "success"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/admin/assign")
def assign_candidate(payload: AssignRequest):
    """Gán ứng viên cho nhân viên phụ trách"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Lấy tên nhân viên để lưu vào assigned_to
        c.execute("SELECT full_name FROM users WHERE id = ?", (payload.user_id,))
        user = c.fetchone()
        if not user:
            conn.close()
            return {"status": "error", "message": "Không tìm thấy nhân viên!"}
        
        user_name = user[0]
        
        # Cập nhật cột assigned_to trong bảng candidates
        c.execute("UPDATE candidates SET assigned_to = ? WHERE id = ?", (user_name, payload.candidate_id))
        
        # ===== THÊM CODE TẠO THÔNG BÁO =====
        c.execute("""
            INSERT INTO notifications (user_name, title, content)
            VALUES (?, ?, ?)
        """, (user_name, "Bạn có Lead mới", f"Ứng viên #{payload.candidate_id} vừa được phân công cho bạn."))
        # ===== KẾT THÚC =====
        
        conn.commit()
        conn.close()
        return {"status": "success", "message": f"Đã gán cho {user_name}"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

# ==========================================
# API SỬA / XÓA ỨNG VIÊN (DÀNH CHO ADMIN)
# ==========================================

class UpdateCandidateRequest(BaseModel):
    nguoi_gui: str
    visa_mong_muon: str = None
    nganh_nghe: str = None
    dia_diem: str = None
    trinh_do_tieng_nhat: str = None
    gioi_tinh: str = None
    phone: str = None
    address: str = None

@app.put("/api/admin/update-candidate/{candidate_id}")
def update_candidate(candidate_id: int, payload: UpdateCandidateRequest):
    """Cập nhật thông tin ứng viên (Admin)"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Kiểm tra ứng viên có tồn tại không
        c.execute("SELECT id FROM candidates WHERE id = ?", (candidate_id,))
        if not c.fetchone():
            conn.close()
            return {"status": "error", "message": "Không tìm thấy ứng viên!"}
        
        # Cập nhật thông tin
        c.execute("""
            UPDATE candidates 
            SET nguoi_gui = ?, visa_mong_muon = ?, nganh_nghe = ?, 
                dia_diem = ?, trinh_do_tieng_nhat = ?, gioi_tinh = ?, 
                phone = ?, address = ?
            WHERE id = ?
        """, (
            payload.nguoi_gui, payload.visa_mong_muon, payload.nganh_nghe,
            payload.dia_diem, payload.trinh_do_tieng_nhat, payload.gioi_tinh,
            payload.phone, payload.address, candidate_id
        ))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật ứng viên thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.delete("/api/admin/delete-candidate/{candidate_id}")
def delete_candidate(candidate_id: int):
    """Xóa ứng viên (Admin)"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Kiểm tra ứng viên có tồn tại không
        c.execute("SELECT id FROM candidates WHERE id = ?", (candidate_id,))
        if not c.fetchone():
            conn.close()
            return {"status": "error", "message": "Không tìm thấy ứng viên!"}
        
        # Xóa ứng viên
        c.execute("DELETE FROM candidates WHERE id = ?", (candidate_id,))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Xóa ứng viên thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}
    
@app.post("/api/admin/toggle-user-status")
def toggle_user_status(payload: ToggleStatusRequest):
    """Khóa hoặc mở khóa tài khoản người dùng"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        
        # Không cho phép khóa tài khoản admin gốc
        c.execute("SELECT username FROM users WHERE id = ?", (payload.user_id,))
        user = c.fetchone()
        if user and user[0] == 'admin':
            conn.close()
            return {"status": "error", "message": "Không thể khóa tài khoản Admin gốc!"}
        
        status_value = 1 if payload.is_active else 0
        c.execute("UPDATE users SET is_active = ? WHERE id = ?", (status_value, payload.user_id))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Cập nhật trạng thái thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

class ResetPasswordRequest(BaseModel):
    user_id: int
    new_password: str

@app.post("/api/admin/reset-password")
def reset_password(payload: ResetPasswordRequest):
    """Đặt lại mật khẩu cho người dùng"""
    try:
        conn = database.get_connection()
        c = conn.cursor()
        hashed_pass = database.hash_password(payload.new_password)
        c.execute("UPDATE users SET password = ? WHERE id = ?", (hashed_pass, payload.user_id))
        conn.commit()
        conn.close()
        return {"status": "success", "message": "Đặt lại mật khẩu thành công"}
    except Exception as e:
        return {"status": "error", "message": str(e)}

@app.post("/api/login")
def login(payload: LoginRequest):
    conn = database.get_connection()
    c = conn.cursor()
    
    hashed_pass = hashlib.sha256(payload.password.encode()).hexdigest()
    
    # THÊM is_active VÀO CÂU QUERY
    c.execute("SELECT id, username, full_name, role, is_active FROM users WHERE username = ? AND password = ?", 
              (payload.username, hashed_pass))
    user = c.fetchone()
    conn.close()
    
    if user:
        if user[4] == 0:  # Nếu is_active = 0
            return {"status": "error", "message": "Tài khoản đã bị khóa!"}
        
        return {
            "status": "success",
            "data": {
                "id": user[0],
                "username": user[1],
                "full_name": user[2],
                "role": user[3]
            }
        }
    else:
        return {"status": "error", "message": "Tên đăng nhập hoặc mật khẩu không đúng!"}

@app.get("/admin/users", response_class=HTMLResponse)
def read_admin_users(request: Request):
    return admin_templates.TemplateResponse(request=request, name="users.html", context={})

@app.get("/admin/job_orders", response_class=HTMLResponse)
def read_admin_job_orders(request: Request):
    return admin_templates.TemplateResponse(request=request, name="job_orders.html", context={})

@app.get("/admin/assignments", response_class=HTMLResponse)
def read_admin_assignments(request: Request):
    return admin_templates.TemplateResponse(request=request, name="assignments.html", context={})

@app.get("/admin/reports", response_class=HTMLResponse)
def read_admin_reports(request: Request):
    return admin_templates.TemplateResponse(request=request, name="reports.html", context={})

@app.get("/admin/ai_management", response_class=HTMLResponse)
def read_admin_ai_management(request: Request):
    return admin_templates.TemplateResponse(request=request, name="ai_management.html", context={})

@app.get("/admin/automation", response_class=HTMLResponse)
def read_admin_automation(request: Request):
    return admin_templates.TemplateResponse(request=request, name="automation.html", context={})

@app.get("/admin/data_management", response_class=HTMLResponse)
def read_admin_data_management(request: Request):
    return admin_templates.TemplateResponse(request=request, name="data_management.html", context={})

@app.get("/admin/settings", response_class=HTMLResponse)
def read_admin_settings(request: Request):
    return admin_templates.TemplateResponse(request=request, name="settings.html", context={})

# Cấu hình template cho Sale.
sale_templates = Jinja2Templates(directory=os.path.join(FRONTEND_DIR, "sale"))

@app.get("/sale/", response_class=HTMLResponse)
def read_sale_dashboard(request: Request):
    return sale_templates.TemplateResponse(request=request, name="index.html", context={})

@app.get("/sale/my_leads", response_class=HTMLResponse)
def read_sale_my_leads(request: Request):
    return sale_templates.TemplateResponse(request=request, name="my_leads.html", context={})

@app.get("/sale/candidates", response_class=HTMLResponse)
def read_sale_candidates(request: Request):
    return sale_templates.TemplateResponse(request=request, name="candidates.html", context={})

@app.get("/sale/pipeline", response_class=HTMLResponse)
def read_sale_pipeline(request: Request):
    return sale_templates.TemplateResponse(request=request, name="pipeline.html", context={})

@app.get("/sale/job_orders", response_class=HTMLResponse)
def read_sale_job_orders(request: Request):
    return sale_templates.TemplateResponse(request=request, name="job_orders.html", context={})

@app.get("/sale/calendar", response_class=HTMLResponse)
def read_sale_calendar(request: Request):
    return sale_templates.TemplateResponse(request=request, name="calendar.html", context={})

@app.get("/sale/tasks", response_class=HTMLResponse)
def read_sale_tasks(request: Request):
    return sale_templates.TemplateResponse(request=request, name="tasks.html", context={})

@app.get("/sale/history", response_class=HTMLResponse)
def read_sale_history(request: Request):
    return sale_templates.TemplateResponse(request=request, name="history.html", context={})

@app.get("/sale/notifications", response_class=HTMLResponse)
def read_sale_notifications(request: Request):
    return sale_templates.TemplateResponse(request=request, name="notifications.html", context={})

@app.get("/register", response_class=HTMLResponse)
def read_register_page(request: Request):
    return admin_templates.TemplateResponse(request=request, name="register.html", context={})

@app.get("/sale/profile", response_class=HTMLResponse)
def read_sale_profile(request: Request):
    return sale_templates.TemplateResponse(request=request, name="profile.html", context={})

@app.get("/sale/es_candidates", response_class=HTMLResponse)
def read_sale_es_candidates(request: Request):
    return sale_templates.TemplateResponse(request=request, name="es_candidates.html", context={})
# ==========================================
# CẤU HÌNH PHỤC VỤ FILE HTML TĨNH (SIDEBAR...)
# ==========================================
app.mount("/", StaticFiles(directory=FRONTEND_DIR, html=True), name="frontend_static")