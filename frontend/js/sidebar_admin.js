// =====================================
// QUẢN LÝ CHẾ ĐỘ SÁNG/TỐI TOÀN CỤC
// =====================================
document.addEventListener("DOMContentLoaded", function() {
    // 1. Khôi phục theme đã lưu
    const savedTheme = localStorage.getItem('admin_theme');
    if (savedTheme === 'light') {
        document.body.classList.add('light-mode');
    } else {
        document.body.classList.remove('light-mode');
    }

    // 2. Tải sidebar
    const sidebarContainer = document.getElementById('sidebar-container');
    if (sidebarContainer) {
        fetch('/admin/sidebar.html')
            .then(response => response.text())
            .then(html => {
                sidebarContainer.innerHTML = html;
                
                // Highlight menu hiện tại
                const currentPath = window.location.pathname;
                const menuItems = document.querySelectorAll('.menu-item');
                menuItems.forEach(item => {
                    const page = item.getAttribute('data-page');
                    if (
                        (currentPath === '/admin/' && page === 'dashboard') ||
                        (currentPath.includes('users') && page === 'users') ||
                        (currentPath.includes('leads') && page === 'leads') ||
                        (currentPath.includes('job_orders') && page === 'job_orders') ||
                        (currentPath.includes('assignments') && page === 'assignments') ||
                        (currentPath.includes('reports') && page === 'reports')
                    ) {
                        item.classList.add('active');
                    }
                });

                updateToggleBtnIcon();
                createFloatingOpenBtn(); // Tạo nút mở nổi
            })
            .catch(error => console.error('Lỗi tải sidebar admin:', error));
    }
});

// Hàm chuyển đổi theme
function toggleAdminTheme() {
    const body = document.body;
    body.classList.toggle('light-mode');
    if (body.classList.contains('light-mode')) {
        localStorage.setItem('admin_theme', 'light');
    } else {
        localStorage.setItem('admin_theme', 'dark');
    }
    updateToggleBtnIcon();
}

function updateToggleBtnIcon() {
    const btns = document.querySelectorAll('.btn-toggle-mode');
    const isLight = document.body.classList.contains('light-mode');
    btns.forEach(btn => {
        btn.innerText = isLight ? '☀️' : '🌙';
    });
}

function logout() {
    localStorage.removeItem('currentUser');
    window.location.replace('/login');
}

// =====================================
// LOGIC MỞ / ĐÓNG SIDEBAR
// =====================================
function closeSidebar() {
    const sidebar = document.getElementById('sidebarContainer') || document.querySelector('.sidebar-container-fixed');
    const overlay = document.getElementById('sidebarOverlay');
    if (sidebar) sidebar.classList.remove('open');
    if (overlay) overlay.classList.remove('active');
    
    // Hiện lại nút nổi mở sidebar
    const floatBtn = document.getElementById('floatingOpenBtn');
    if (floatBtn) floatBtn.style.display = 'flex';
}

function openSidebar() {
    const sidebar = document.getElementById('sidebarContainer') || document.querySelector('.sidebar-container-fixed');
    const overlay = document.getElementById('sidebarOverlay');
    if (sidebar) sidebar.classList.add('open');
    if (overlay) overlay.classList.add('active');

    // Ẩn nút nổi đi khi đã mở
    const floatBtn = document.getElementById('floatingOpenBtn');
    if (floatBtn) floatBtn.style.display = 'none';
}

// Tạo nút mở nổi ở góc trái màn hình (chỉ hiện trên mobile)
function createFloatingOpenBtn() {
    if (document.getElementById('floatingOpenBtn')) return; // Tránh tạo trùng

    const btn = document.createElement('button');
    btn.id = 'floatingOpenBtn';
    btn.innerHTML = '☰';
    btn.title = 'Mở menu';
    btn.onclick = openSidebar;

    // CSS cho nút nổi
    btn.style.position = 'fixed';
    btn.style.bottom = '20px';
    btn.style.left = '20px';
    btn.style.zIndex = '900';
    btn.style.width = '50px';
    btn.style.height = '50px';
    btn.style.borderRadius = '50%';
    btn.style.background = '#3b82f6';
    btn.style.color = 'white';
    btn.style.border = 'none';
    btn.style.fontSize = '24px';
    btn.style.boxShadow = '0 4px 10px rgba(0,0,0,0.3)';
    btn.style.cursor = 'pointer';
    btn.style.display = 'none';
    btn.style.alignItems = 'center';
    btn.style.justifyContent = 'center';

    document.body.appendChild(btn);

    // Chỉ hiển thị trên mobile
    const mediaQuery = window.matchMedia('(max-width: 768px)');
    function handleMobile(e) {
        if (e.matches) {
            // Nếu sidebar đang đóng thì hiện nút
            const sidebar = document.getElementById('sidebarContainer') || document.querySelector('.sidebar-container-fixed');
            if (!sidebar || !sidebar.classList.contains('open')) {
                btn.style.display = 'flex';
            }
        } else {
            btn.style.display = 'none';
        }
    }
    mediaQuery.addListener(handleMobile);
    handleMobile(mediaQuery);
}