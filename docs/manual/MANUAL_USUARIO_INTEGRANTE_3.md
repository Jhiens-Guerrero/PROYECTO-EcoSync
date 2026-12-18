# Manual de usuario — Personal, catálogo, canje, alertas y panel

> Sección del manual de usuario de EcoSync aportada por el Integrante 3 (RF-006, RF-012, RF-017,
> RF-019, RF-020, RF-022). La compila el Integrante 1 junto con las demás secciones.
> Las capturas están en `docs/evidencias/integrante-3/`.

## Quién usa cada pantalla

| Pantalla | Dirección | Roles | Para qué |
| --- | --- | --- | --- |
| Personal | `staff.html` | ADMIN, SUPERVISOR | Registrar y administrar al personal; asignar turnos y zonas |
| Catálogo | `catalog.html` | CIUDADANO | Canjear Puntos Ecológicos y seguir sus canjes |
| Alertas | `inbox.html` | CIUDADANO | Leer los avisos de llegada del camión |
| Panel | `dashboard.html` | ADMIN, COORDINADOR (todo); SUPERVISOR (solo métricas) | Ver indicadores, administrar el catálogo y entregar o anular canjes |

Todas las pantallas aparecen en la barra superior después de iniciar sesión. Si un usuario abre una
pantalla que no le corresponde, el sistema lo devuelve a su página de inicio. El COORDINADOR entra
directamente al **Panel**.

---

## 1. Personal operativo (`staff.html`)

![Pantalla de personal vista por un supervisor](../evidencias/integrante-3/01_staff_supervisor.png)

**Qué puede hacer cada rol**

- **ADMIN:** gestiona coordinadores, supervisores, operarios y conductores.
- **SUPERVISOR:** gestiona solo conductores y operarios. No ve a coordinadores ni a otros supervisores.

### 1.1 Registrar a un trabajador
1. En **Registrar personal**, escriba el nombre completo y el correo.
2. Escriba una contraseña inicial de al menos 8 caracteres, con letras y números.
3. Elija el **Rol**. La lista solo muestra los roles que usted puede gestionar.
4. Indique el **Sector** y pulse **Registrar**.
5. El trabajador aparece en la tabla **Personal a tu cargo**. Entréguele la contraseña por un canal seguro.

> Si el correo ya existe, aparece «Correo electrónico ya registrado».

### 1.2 Editar datos, restablecer la contraseña y asignar turno
1. En la fila del trabajador, pulse **Gestionar**. Debajo se abre el panel *Gestionar a …*.
2. **Datos:** corrija el nombre, el correo o el sector y pulse **Guardar cambios**. El rol no se puede cambiar.
3. **Restablecer contraseña:** escriba la nueva contraseña y pulse **Restablecer**. La anterior deja de servir de inmediato.
4. **Turno y zona** (solo para conductores y operarios): elija Mañana, Tarde o Noche, escriba la zona y
   pulse **Asignar turno**. La tabla muestra el turno vigente. Cada trabajador tiene un solo turno: si
   asigna otro, reemplaza al anterior.
5. Cierre el panel con la **X**.

### 1.3 Desactivar y reactivar
- **Desactivar:** el trabajador ya no puede iniciar sesión, pero su historial se conserva. El estado pasa a *Inactivo*.
- **Reactivar:** vuelve a habilitar el acceso con su misma contraseña.

> Una sesión que ya estaba abierta caduca sola en un máximo de 30 minutos.

![Pantalla de personal vista por el administrador](../evidencias/integrante-3/02_staff_admin.png)

---

## 2. Catálogo de recompensas y canje (`catalog.html`) — ciudadano

![Catálogo del ciudadano](../evidencias/integrante-3/03_catalogo_ciudadano.png)

1. Entre en **Catálogo**. Arriba a la derecha se muestra su **saldo disponible**. También puede llegar
   desde **Mi billetera → Canjear en el catálogo**.
2. Cada tarjeta muestra la categoría, el nombre, la descripción, el costo en puntos y las unidades disponibles.
3. El botón **Canjear** solo se activa si su saldo alcanza y si quedan unidades. Si no, la tarjeta
   indica «Te faltan N puntos» o «Esta recompensa se agotó».
4. Pulse **Canjear** y confirme. El sistema descuenta los puntos, muestra su nuevo saldo y registra el
   movimiento *Canje* en **Mi billetera**.
5. En **Mis canjes** puede seguir cada canje:
   - **Por entregar:** la municipalidad aún no le entregó la recompensa.
   - **Entregado:** ya la recibió.
   - **Anulado (puntos devueltos):** se anuló y los puntos volvieron a su saldo. En la billetera aparece «Anulación del canje #N».

> Si otra persona se lleva la última unidad un instante antes que usted, verá «Esta recompensa se agotó» y no se le descontará nada.

---

## 3. Mis alertas (`inbox.html`) — ciudadano

![Bandeja de alertas](../evidencias/integrante-3/04_bandeja_alertas.png)

1. Cuando el conductor anuncia que se acerca a su sector y usted tiene un paquete *Drop & Go*
   registrado, recibe la alerta **«Camión de Reciclaje en Proximidad»**.
2. En **Alertas**, el número **Sin leer** indica cuántas alertas no ha leído. Las nuevas llevan la etiqueta **Nueva**.
3. Pulse **Marcar como leída** en una alerta, o **Marcar todas como leídas**.
4. Active **Mostrar solo no leídas** para ocultar las que ya leyó. Use **Actualizar** para ver si llegaron alertas nuevas.

---

## 4. Panel de control (`dashboard.html`)

![Panel del coordinador](../evidencias/integrante-3/05_panel_coordinador.png)

### 4.1 Métricas (ADMIN, COORDINADOR y SUPERVISOR)
- Elija el **Periodo**: último día, 7, 30 o 90 días, o un año.
- Con **Tiempo real** activado, las cifras se actualizan solas cada 30 segundos mientras la pestaña está
  visible. Desactívelo para pausar; **Actualizar** fuerza una lectura inmediata.

| Indicador | Significado |
| --- | --- |
| Contenedores activos | Disponibles + llenos (debajo, el detalle con los inactivos) |
| Rutas en curso | Rutas no completadas; debajo, las completadas y las paradas vaciadas en el periodo |
| Paquetes procesados | Paquetes validados en planta en el periodo; debajo, los rechazados |
| Material reciclado | Kilos validados y CO₂ evitado en el periodo |
| Puntos otorgados | Puntos acreditados por reciclaje en el periodo |
| Puntos canjeados (netos) | Puntos canjeados menos los devueltos por anulaciones |
| Canjes por entregar | Canjes en estado *Por entregar* (sin importar el periodo) |
| Denuncias pendientes | Reportes de basura abandonada sin atender |

La tabla **Material por tipo** reparte el peso y los puntos por material.

![Panel visto por un supervisor (solo métricas)](../evidencias/integrante-3/06_panel_supervisor.png)

### 4.2 Catálogo de recompensas (ADMIN y COORDINADOR)
1. **Publicar:** complete el nombre, la categoría (puede elegir una sugerida o escribir una nueva, por
   ejemplo `FERIA_VERDE`), los puntos, el stock (déjelo vacío si no hay límite) y la descripción.
   Pulse **Publicar**.
2. **Editar:** pulse **Editar** en la fila, cambie los datos y pulse **Guardar cambios**. El nombre no
   se puede cambiar, para no alterar el historial de canjes; si hace falta otro nombre, cree una recompensa nueva.
3. **Desactivar / Reactivar:** al desactivar, la recompensa desaparece del catálogo del ciudadano, pero
   los canjes anteriores se conservan.

> Cambiar el precio no altera los canjes ya hechos: cada canje guarda el nombre y los puntos que realmente se pagaron.

### 4.3 Canjes por entregar (ADMIN y COORDINADOR)
- **Entregar:** márquelo cuando el ciudadano reciba la recompensa. Un canje entregado ya no se puede anular.
- **Anular:** confirme el aviso; los puntos y la unidad de stock se devuelven. Un canje anulado no se puede volver a anular.

---

## Mensajes frecuentes

| Mensaje | Qué significa | Qué hacer |
| --- | --- | --- |
| «Tu rol no puede registrar personal con rol …» | Un supervisor intentó crear un coordinador o un supervisor | Pedirlo a un administrador |
| «Saldo insuficiente: tienes X puntos y necesitas Y» | El saldo no alcanza | Reciclar más o elegir otra recompensa |
| «Esta recompensa se agotó» | No quedan unidades | Elegir otra |
| «El canje ya está ENTREGADO / ANULADO …» | Otra persona ya gestionó ese canje | Pulsar **Actualizar** |
| «La contraseña debe tener …» | La contraseña no cumple la política | Usar 8 o más caracteres, con letras y números |
