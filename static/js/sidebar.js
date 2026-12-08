/**
 * Prados Pets — Sidebar responsive y cierre automático tras inactividad
 */
document.addEventListener('DOMContentLoaded', function() {
  const toggleBtn = document.getElementById('sidebar-toggle-btn');
  const closeBtn = document.getElementById('sidebar-close-btn');
  const backdrop = document.getElementById('sidebar-backdrop');
  const sidebar = document.getElementById('sidebar');

  function openSidebar() {
    document.body.classList.add('sidebar-is-open');
  }

  function closeSidebar() {
    document.body.classList.remove('sidebar-is-open');
  }

  if (toggleBtn) {
    toggleBtn.addEventListener('click', function(e) {
      e.stopPropagation();
      openSidebar();
    });
  }

  if (closeBtn) {
    closeBtn.addEventListener('click', function(e) {
      e.stopPropagation();
      closeSidebar();
    });
  }

  if (backdrop) {
    backdrop.addEventListener('click', closeSidebar);
  }

  document.addEventListener('keydown', function(e) {
    if (e.key === 'Escape') {
      closeSidebar();
    }
  });

  if (sidebar) {
    const navItems = sidebar.querySelectorAll('a.sidebar__item');
    navItems.forEach(item => {
      item.addEventListener('click', function() {
        if (window.innerWidth <= 768) {
          closeSidebar();
        }
      });
    });

    // Control de inactividad en el navegador (sincronizado entre pestañas).
    // Si pasa 1 hora sin actividad, recarga para que el servidor cierre la sesión
    // y redirija al inicio de sesión con el aviso correspondiente.
    const limiteSeg = parseInt(sidebar.dataset.sesionLimite || '3600', 10);
    if (limiteSeg > 0) {
      const CLAVE_STORAGE = 'pp-ultima-actividad';
      // 2 s de margen para asegurar que el servidor ya considere vencida la sesión.
      const limiteMs = (limiteSeg + 2) * 1000;
      let ultimaLocal = Date.now();
      let ultimoGuardado = 0;
      let redirigiendo = false;

      function leerUltima() {
        try {
          const guardada = parseInt(localStorage.getItem(CLAVE_STORAGE) || '0', 10);
          return Math.max(ultimaLocal, Number.isFinite(guardada) ? guardada : 0);
        } catch (e) {
          return ultimaLocal;
        }
      }

      function registrarActividad() {
        const ahora = Date.now();
        ultimaLocal = ahora;
        if (ahora - ultimoGuardado >= 15000) {
          ultimoGuardado = ahora;
          try { localStorage.setItem(CLAVE_STORAGE, String(ahora)); } catch (e) {}
        }
      }

      function revisarVencimiento() {
        if (redirigiendo) return;
        if (Date.now() - leerUltima() >= limiteMs) {
          redirigiendo = true;
          window.location.reload();
        }
      }

      // Al cargar una página autenticada, esta navegación cuenta como actividad.
      try { localStorage.setItem(CLAVE_STORAGE, String(ultimaLocal)); } catch (e) {}

      ['pointerdown', 'keydown', 'scroll', 'touchstart'].forEach(ev => {
        window.addEventListener(ev, registrarActividad, { passive: true });
      });

      document.addEventListener('visibilitychange', function() {
        if (!document.hidden) {
          revisarVencimiento();
        }
      });

      window.setInterval(revisarVencimiento, 15000);
    }
  }
});
