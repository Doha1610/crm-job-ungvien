// frontend/js/sidebar_manager.js

document.addEventListener("DOMContentLoaded", function() {
    const sidebarContainer = document.getElementById('sidebar-container');
    if (sidebarContainer) {
        // Tải nội dung file sidebar.html từ thư mục manager/
        fetch('/manager/sidebar.html')
            .then(response => {
                if (!response.ok) throw new Error("Không tìm thấy file sidebar.html");
                return response.text();
            })
            .then(html => {
                sidebarContainer.innerHTML = html;
                
                // Xác định trang hiện tại để highlight menu
                const currentPath = window.location.pathname;
                const menuItems = document.querySelectorAll('.menu-item');
                
                menuItems.forEach(item => {
                    const page = item.getAttribute('data-page');
                    
                    // Logic highlight cho các trang của Manager
                    if (
                        (currentPath === '/manager/' && page === 'dashboard') ||
                        (currentPath.includes('team') && page === 'team') ||
                        (currentPath.includes('reports') && page === 'reports')
                    ) {
                        item.classList.add('active');
                    }
                });
            })
            .catch(error => console.error('Lỗi tải sidebar manager:', error));
    }
});

// Hàm đăng xuất
function logout() {
    // Xóa thông tin người dùng khỏi localStorage
    localStorage.removeItem('currentUser');
    
    // Chuyển hướng về trang đăng nhập
    window.location.replace('/login');
}