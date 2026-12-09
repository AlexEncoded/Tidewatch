# Almacenamiento de copias de seguridad de PostgreSQL

[English](README.md) | [Español](README.es.md)

Este módulo aprovisiona una cuenta StorageV2 para los archivos de volcado de
PostgreSQL. Requiere HTTPS y TLS 1.2, deshabilita el acceso anónimo a los
contenedores y la autorización con Shared Key, y habilita la autenticación de
Entra, el versionado de blobs y el borrado temporal. Los blobs de copia actuales
y sus versiones anteriores se eliminan mediante reglas de ciclo de vida tras
sus respectivos periodos de retención configurados.

El contenedor privado se crea por separado con Azure CLI para que la identidad
de aprovisionamiento de Terraform no necesite permisos amplios en el plano de
datos de blobs. Quien lo invoque debe crear el contenedor y asignar un rol de
datos de Blob con alcance limitado antes de usar `scripts/postgres-backup.ps1`
o `scripts/postgres-restore.ps1`.

El acceso a la red pública se filtra mediante un firewall que deniega por
defecto. Define `allowed_ip_ranges` con el CIDR IPv4 público de quien opera
(normalmente `/32`) antes de usar Azure CLI; una lista vacía bloquea a los
clientes públicos. El módulo no configura un endpoint privado. El acceso a los
datos sigue requiriendo autorización de Entra.
