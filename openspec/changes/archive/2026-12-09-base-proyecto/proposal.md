# Proposal

## Why

El negocio gestiona ventas, stock y despachos en planillas Excel y el repositorio todavía no tiene código. Antes de construir pedidos, inventario, rutas, WhatsApp y proyección (demo local el 21 de diciembre de 2026) se necesita una base ejecutable, con acceso restringido al administrador y una interfaz responsiva sobre la cual agregar cada módulo.

## What Changes

- Entorno local con Docker Compose: PostgreSQL, backend Django gestionado con UV y frontend React, levantados con un solo comando.
- Archivo `.env.example` con las variables necesarias; los secretos quedan fuera de git.
- Inicio de sesión con la cuenta de Google personal (OAuth), limitado a una lista de correos autorizados. Sin contraseñas propias ni registro abierto.
- Cierre de sesión y protección de las pantallas y de la API para usuarios no autenticados.
- Estructura de la aplicación en español, responsiva (REQ-06), con navegación hacia las secciones futuras.
- README con los pasos de puesta en marcha, incluida la creación de las credenciales de Google.

Fuera de alcance: clientes, pedidos, inventario, rutas, WhatsApp, proyección, roles de usuario y despliegue en un servidor.

## Capabilities

### New Capabilities
- `user-auth`: acceso con Google restringido a correos autorizados, sesión, cierre de sesión y protección de recursos.
- `app-shell`: estructura responsiva de la aplicación, navegación entre secciones y estados generales de carga y error.

### Modified Capabilities

Ninguna; el proyecto no tiene specs previas.

## Impact

- Código nuevo en `backend/` y `frontend/`, más `compose.yaml`, `.env.example`, `.gitignore` y `README.md`.
- Dependencias principales: Django, Django REST Framework, django-allauth, React, Vite y PostgreSQL.
- Servicio externo: Google OAuth. Requiere crear un cliente OAuth en Google Cloud Console y conexión a internet para iniciar sesión.
