document.addEventListener("DOMContentLoaded", function() {
    const sidebarContainer = document.getElementById('sidebar-container');
    if (sidebarContainer) {
        fetch('/sale/sidebar.html')
            .then(response => response.text())
            .then(html => {
                sidebarContainer.innerHTML = html;
                // Highlight menu
                const currentPath = window.location.pathname;
                document.querySelectorAll('.menu-item').forEach(item => {
                    if (currentPath.includes(item.getAttribute('href'))) {
                        item.classList.add('active');
                    }
                });
            })
            .catch(error => console.error('Lỗi tải sidebar sale:', error));
    }
});