document.addEventListener("DOMContentLoaded", function() {
    const sidebarContainer = document.getElementById('sidebar-container');
    if (sidebarContainer) {
        fetch('/sale/sidebar.html')
            .then(response => response.text())
            .then(html => {
                sidebarContainer.innerHTML = html;
                
                // Highlight menu hiện tại
                const currentPath = window.location.pathname;
                const menuItems = document.querySelectorAll('.menu-item');
                
                menuItems.forEach(item => {
                    const href = item.getAttribute('href');
                    // Nếu đường dẫn hiện tại khớp với href của menu (trừ trang chủ)
                    if (currentPath === href || (href !== '/sale/' && currentPath.includes(href))) {
                        item.classList.add('active');
                    }
                    // Xử lý riêng cho trang chủ Dashboard
                    if (currentPath === '/sale/' && href === '/sale/') {
                        item.classList.add('active');
                    }
                });
            })
            .catch(error => console.error('Lỗi tải sidebar sale:', error));
    }
});
function logout() {
    // Xóa thông tin người dùng khỏi localStorage
    localStorage.removeItem('currentUser');
    
    // Chuyển hướng về trang đăng nhập
    window.location.replace('/login');
}