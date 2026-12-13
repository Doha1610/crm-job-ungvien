document.addEventListener("DOMContentLoaded", function() {
    const sidebarContainer = document.getElementById('sidebar-container');

    if (sidebarContainer) {
        fetch('/sale/sidebar.html')
            .then(response => response.text())
            .then(html => {
                sidebarContainer.innerHTML = html;

                // Highlight menu hiện tại
                const currentPath = window.location.pathname;
                document.querySelectorAll('.menu-item').forEach(item => {
                    const href = item.getAttribute('href');
                    if (currentPath === href || (href !== '/sale/' && currentPath.includes(href))) {
                        item.classList.add('active');
                    }
                    if (currentPath === '/sale/' && href === '/sale/') {
                        item.classList.add('active');
                    }
                });
            })
            .catch(error => console.error('Lỗi tải sidebar sale:', error));
    }
});

function logout() {
    localStorage.removeItem('currentUser');
    window.location.replace('/login');
}