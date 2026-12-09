# Trivy

[English](README.md) | [Español](README.es.md)

Trivy se ejecuta en GitHub Actions para analizar:

- Dependencias y archivos del repositorio.
- Configuración de Terraform y Kubernetes.
- Secretos detectables.
- Imágenes Docker de la API y del worker.

El pipeline falla ante vulnerabilidades `HIGH` o `CRITICAL` no corregidas.
Las excepciones deben documentarse y limitarse a los casos con justificación
técnica en un archivo `.trivyignore`.
