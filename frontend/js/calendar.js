let calendar;

document.addEventListener("DOMContentLoaded", function() {
    initCalendar();
});

// Khởi tạo FullCalendar
function initCalendar() {
    const calendarEl = document.getElementById('calendar');
    calendar = new FullCalendar.Calendar(calendarEl, {
        initialView: 'dayGridMonth',
        locale: 'vi',
        headerToolbar: {
            left: 'prev,next today',
            center: 'title',
            right: 'dayGridMonth,timeGridWeek,timeGridDay' 
        },
        // Hiển thị dữ liệu lịch hẹn TỪ BẢNG INTERVIEWS MỚI
        events: function(info, successCallback, failureCallback) {
            fetch('/api/interviews')
                .then(res => res.json())
                .then(data => {
                    // data trả về là một mảng trực tiếp (từ API mới)
                    const events = data.map(appt => ({
                        id: appt.id,
                        title: appt.title,
                        // FullCalendar thích format có chữ T: YYYY-MM-DDTHH:MM:SS
                        start: appt.start.replace(" ", "T"), 
                        end: appt.end ? appt.end.replace(" ", "T") : null,
                        backgroundColor: '#3b82f6', // Màu xanh dương cho lịch phỏng vấn
                        borderColor: 'transparent'
                    }));
                    successCallback(events);
                })
                .catch(err => {
                    console.error("Lỗi tải lịch:", err);
                    failureCallback(err);
                });
        },
        // Xử lý sự kiện khi click vào một lịch hẹn
        eventClick: function(info) {
            const timeStr = info.event.start.toLocaleString('vi-VN', {
                hour: '2-digit', minute: '2-digit', day: '2-digit', month: '2-digit', year: 'numeric'
            });
            alert(`📅 CHI TIẾT LỊCH HẸN\n\n📌 Nội dung: ${info.event.title}\n⏰ Thời gian: ${timeStr}`);
        }
    });
    calendar.render();
    
    // Gán ra biến toàn cục để file HTML có thể gọi calendar.refetchEvents()
    window.calendar = calendar; 
}

// Hàm hỗ trợ load lại lịch (nếu cần gọi từ nơi khác)
function loadAppointments() {
    if (window.calendar) window.calendar.refetchEvents();
}