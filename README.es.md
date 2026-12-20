# Omarchy Proton Mail

[English](README.md) | **Español** | [Français](README.fr.md) | [Deutsch](README.de.md) | [Italiano](README.it.md) | [中文](README.zh.md)

Plugin para el shell de [Omarchy](https://omarchy.org) que muestra en la barra
el **número de correos sin leer de Proton Mail**, lanza una **notificación de
escritorio** cuando llega correo nuevo y, si lo activas, lista tus **mensajes
más recientes** en un panel.

Sin extensión de navegador y sin Proton Mail Bridge. Funciona con cuentas
Proton gratuitas y de pago. Probado en Omarchy 4.6.

![Panel con los mensajes recientes](preview.png)

![Notificación de correo nuevo](docs/notification.png)

## Instalación

```bash
omarchy plugin add https://github.com/686f6c61/Omarchy-Proton-Mail --enable
```

Eso es todo: el plugin vive entero en su carpeta
(`~/.config/omarchy/plugins/io.github.686f6c61.proton-mail/`), no copia nada a
otros sitios y no toca ninguna otra configuración. No hace falta ningún
permiso de administrador.

Pulsa el widget y elige **Abrir Proton Mail**. Se abre como ventana de
aplicación web con su propio perfil de navegador, así que inicias sesión una
sola vez, aparte de tu navegador principal.

### Dependencias

Todo salvo el navegador viene ya con Omarchy:

- Un navegador basado en Chromium (Brave, Chrome, Chromium, Edge, Vivaldi,
  Opera o Helium) para abrir la aplicación web. Se usa tu navegador
  predeterminado si es uno de ellos.
- `python3` (solo biblioteca estándar), `jq` y `hyprctl`.

### Opcional: entrada en el lanzador de aplicaciones

El widget basta para abrir Proton Mail. Si además lo quieres en el lanzador
(SUPER + ESPACIO), crea tú la entrada:

```bash
P=~/.config/omarchy/plugins/io.github.686f6c61.proton-mail
omarchy webapp install "Proton Mail" https://mail.proton.me \
  "$P/assets/proton-mail.png" "$P/bin/omarchy-protonmail-focus-or-launch"
```

Añade ` --messages` dentro del último argumento entrecomillado si usas la
lista de mensajes (ver más abajo).

## Uso

- **Clic izquierdo o derecho**: abre el panel. Muestra el estado, una fila que
  abre o enfoca Proton Mail y los dos interruptores.
- **Clic central**: abre o enfoca Proton Mail directamente. Si ya hay una
  ventana se enfoca; nunca se duplica.
- **Teclado**, con el panel abierto: Arriba/Abajo para moverte, Intro para
  activar, Escape para cerrar.
- Pulsar una notificación también enfoca Proton Mail.

![Estados del widget: cerrado, abierto, sin leer, más de 99](docs/states.png)

| Widget               | Significado                      |
|----------------------|----------------------------------|
| 󰇯 atenuado           | Proton Mail no está abierto      |
| 󰇯 normal             | Abierto, nada sin leer           |
| 󰇮 N (resaltado)      | N mensajes sin leer              |
| 󰇮 99+ (resaltado)    | Más de 99 sin leer               |

En una barra vertical el widget muestra solo el icono; el resaltado y el
tooltip indican el número.

El widget sigue en vivo el idioma de Omarchy (Setup > Region > Language).
Incluye English, Español, Français, Deutsch, Italiano y 简体中文; el resto de
idiomas usan el inglés. Las traducciones son archivos JSON en `i18n/` y se
aceptan nuevas.

## Cómo funciona

**Contador de no leídos.** Proton Mail lo pone en el título de la página
—`(3) Inbox | tu@example.org | Proton Mail`— y el compositor ya comunica los
títulos de las ventanas al shell. El widget los lee de ahí: no hay sondeo, ni
temporizador, ni proceso auxiliar mientras está en la barra. Vale cualquier
ventana: la aplicación web, una pestaña normal del navegador con Proton Mail
o la aplicación de escritorio de Proton si su título lleva el contador.

**Notificaciones.** Cuando el contador sube se envía una notificación. Abrir
Proton Mail con correo ya pendiente no se anuncia.

**Mensajes recientes (opcional, desactivado por defecto).** Activa *Mostrar
mensajes recientes* en el panel, cierra Proton Mail y vuelve a abrirlo desde
el widget. En este modo la aplicación web la arranca
`bin/omarchy-protonmail-broker` con `--remote-debugging-pipe`: el navegador
habla el protocolo DevTools por dos tuberías heredadas del broker, de modo que
**no hay puerto de depuración**, ni fijo ni aleatorio, al que pueda conectarse
nadie más. El broker:

- atiende una única petición de solo lectura en un socket unix de tu
  directorio de ejecución
  (`$XDG_RUNTIME_DIR/omarchy-protonmail/broker.sock`, modo 0600 dentro de un
  directorio 0700, con comprobación del cliente por `SO_PEERCRED`):
  remitente, asunto, hora y marca de no leído de las últimas filas,
  truncados. Sin cuerpos de mensaje, sin cookies y sin forma de ejecutar nada
  en la página;
- recibe esa petición de `bin/omarchy-protonmail-recent`, que el widget
  ejecuta solo al abrir el panel o cuando cambia el contador;
- reenvía a tu navegador predeterminado los enlaces que pulses en un mensaje,
  para que se abran en tu perfil principal. Solo lo hace cuando el propio
  navegador informa de que el enlace lo abrió un clic, una vez por pestaña y
  como máximo cinco veces en diez segundos. Las pestañas que abra cualquier
  otra cosa (un script, una extensión) se quedan donde están, y las ventanas
  que navegan no se tocan nunca, así que el inicio de sesión a través de un
  proveedor de identidad funciona.

Todo proceso que se ejecute con tu usuario está dentro de esta frontera —así
funciona un escritorio Linux—, y por eso la función es algo que activas tú y
no viene por defecto. Con el interruptor apagado no se ejecuta nada de esto:
Proton Mail es una ventana de aplicación web corriente y el plugin solo lee
su título.

El contenido del correo lo escribe quien lo envía. Se limita en longitud en
tres capas (broker, cliente y widget) y solo se dibuja como texto plano.

## Ajustes

Los dos interruptores del panel se guardan al pulsarlos. Todo se puede
cambiar también desde la terminal, en vivo:

```bash
omarchy bar set io.github.686f6c61.proton-mail notify false
omarchy bar set io.github.686f6c61.proton-mail showMessages true
omarchy bar set io.github.686f6c61.proton-mail recentCount 7
omarchy bar set io.github.686f6c61.proton-mail nickname "Mi correo"
```

- `notify` (por defecto `true`): notificación cuando sube el contador.
- `showMessages` (por defecto `false`): lista de mensajes recientes, como se
  describe arriba.
- `recentCount` (1–20, por defecto 5): cuántos mensajes listar.
- `nickname` (por defecto vacío): texto de la cabecera del panel cuando no hay
  nada sin leer, en lugar de «Bandeja al día».

## Solución de problemas

- **El panel pide cerrar Proton Mail y abrirlo desde aquí**: la ventana
  abierta no se arrancó en modo lista de mensajes. Ciérrala y usa el widget.
- **El panel pide iniciar sesión**: inicia sesión en la ventana de Proton
  Mail; su perfil tiene su propia sesión.
- **El contador se queda en cero**: se lee del `(N)` al principio del título
  de la ventana. Compruébalo con `hyprctl clients -j | jq '.[].title'`.
- **La lista sale vacía con la sesión iniciada**: Proton ha cambiado su
  página. Abre una incidencia; los selectores están en
  `bin/omarchy-protonmail-broker`.
- **El panel no cambia tras `omarchy plugin update`**: el shell puede mantener
  cargada la versión anterior de un plugin. Ejecuta `omarchy restart shell`.
- **No se abre nada**: no se ha encontrado un navegador basado en Chromium.
  Instala uno con `omarchy install browser chromium`.

## Actualizar desde 1.x

La versión 2 tiene un identificador de plugin nuevo y ya no usa `install.sh`.
Quita antes la copia antigua; tu sesión de Proton Mail se conserva.

```bash
omarchy plugin remove 686f6c61.proton-mail --yes
rm -f ~/.local/share/omarchy-protonmail/omarchy-protonmail-* ~/.local/share/omarchy-protonmail/proton-mail.*
omarchy webapp remove "Proton Mail"
```

Después instala como se indica arriba. Los ajustes `language` e `intervalSec`
desaparecen: el widget sigue el idioma de Omarchy y ya no hace sondeo.

## Desinstalar

```bash
omarchy plugin remove io.github.686f6c61.proton-mail --yes
```

Para borrar también el perfil de navegador de Proton Mail (tu sesión) y la
entrada opcional del lanzador:

```bash
rm -rf ~/.local/share/omarchy-protonmail
omarchy webapp remove "Proton Mail"
```

## Desarrollo

```bash
node --test tests/*.test.mjs
python3 -m unittest discover -s tests
omarchy plugin validate .
omarchy agent look plugin . --set unread=3 --set mailOpen=true
```

## Licencia

[MIT](LICENSE) © 686f6c61 <github@00b.tech>. Proton Mail es una marca de
Proton AG; este proyecto no está afiliado a Proton ni cuenta con su respaldo.
