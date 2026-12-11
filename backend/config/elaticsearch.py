# backend/config/elaticsearch.py (Lưu ý: Tên file thiếu chữ 's' để tránh trùng thư viện)
from elasticsearch import Elasticsearch
import os
from dotenv import load_dotenv

# Load các biến môi trường từ file .env
load_dotenv()

# Đọc đúng tên biến từ file .env của bạn
ELASTICSEARCH_URL = os.getenv("ELASTICSEARCH_URL", "http://localhost:9200")
ELASTICSEARCH_API_KEY = os.getenv("ELASTICSEARCH_API_KEY", "")

def get_es_client():
    try:
        if ELASTICSEARCH_API_KEY:
            client = Elasticsearch(
                ELASTICSEARCH_URL,
                api_key=ELASTICSEARCH_API_KEY
            )
        else:
            client = Elasticsearch(ELASTICSEARCH_URL)
            
        # Thêm đoạn kiểm tra chi tiết
        info = client.info()
        print("✅ Kết nối Elasticsearch thành công!")
        print(f"📌 Phiên bản Elasticsearch: {info['version']['number']}")
        return client
    except Exception as e:
        # IN RA LỖI CHI TIẾT
        print(f"❌ Lỗi kết nối Elasticsearch: {str(e)}")
        return None

def create_candidates_index(client):
    """Tạo index cho ứng viên trên Elasticsearch"""
    index_name = "candidates"
    
    if not client.indices.exists(index=index_name):
        mapping = {
            "mappings": {
                "properties": {
                    "id": {"type": "integer"},
                    "nguoi_gui": {"type": "text", "analyzer": "standard"},
                    "visa_mong_muon": {"type": "keyword"},
                    "nganh_nghe": {"type": "keyword"},
                    "dia_diem": {"type": "keyword"},
                    "trinh_do_tieng_nhat": {"type": "keyword"},
                    "raw_content": {"type": "text", "analyzer": "standard"},
                    "status": {"type": "keyword"},
                    "assigned_to": {"type": "keyword"}
                }
            }
        }
        client.indices.create(index=index_name, body=mapping)
        print(f"✅ Đã tạo index '{index_name}' trên Elasticsearch!")
    else:
        print(f"ℹ️ Index '{index_name}' đã tồn tại.")

def sync_candidate_to_es(client, candidate_data):
    """Đồng bộ 1 ứng viên từ SQLite lên Elasticsearch"""
    try:
        client.index(
            index="candidates", 
            id=candidate_data["id"], 
            document=candidate_data
        )
        print(f"✅ Đã đồng bộ ứng viên #{candidate_data['id']} lên Elasticsearch")
    except Exception as e:
        print(f"❌ Lỗi đồng bộ ứng viên #{candidate_data.get('id')}: {e}")

def search_candidates_es(client, keyword, location=None):
    """Tìm kiếm ứng viên bằng Elasticsearch"""
    query = {
        "query": {
            "bool": {
                "must": [
                    {"match": {"raw_content": keyword}}
                ],
                "filter": []
            }
        }
    }
    
    if location:
        query["query"]["bool"]["filter"].append({"term": {"dia_diem": location}})
    
    try:
        response = client.search(index="candidates", body=query)
        return [hit["_source"] for hit in response["hits"]["hits"]]
    except Exception as e:
        print(f"❌ Lỗi tìm kiếm: {e}")
        return []

if __name__ == "__main__":
    print("🔄 Đang kiểm tra kết nối Elasticsearch...")
    es = get_es_client()
    if es:
        create_candidates_index(es)
        
        sample_data = {
            "id": 999,
            "nguoi_gui": "Nguyễn Văn Test",
            "visa_mong_muon": "Visa Kỹ sư",
            "nganh_nghe": "IT",
            "dia_diem": "Tokyo",
            "trinh_do_tieng_nhat": "N3",
            "raw_content": "Cần tìm việc làm IT tại Tokyo, có kinh nghiệm Java.",
            "status": "Mới",
            "assigned_to": "Admin"
        }
        sync_candidate_to_es(es, sample_data)
        
        print("\n🔍 Test tìm kiếm từ khóa 'Java':")
        results = search_candidates_es(es, "Java", location="Tokyo")
        for r in results:
            print(f" - Tìm thấy: {r.get('nguoi_gui')} ({r.get('dia_diem')})")
    else:
        print("❌ Dừng chương trình vì không thể kết nối Elasticsearch.")