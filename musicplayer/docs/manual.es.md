# Reproductor de música - manual

## 1. Características
- Reproduce prácticamente cualquier formato de audio. El núcleo de decodificación es FFmpeg; el sonido puede salir por Qt, ALSA (aplay) o PulseAudio (pacat), a su elección.
- Lee etiquetas ID3 (v1, v2.2, v2.3, v2.4, con corrección de errores de codificación cp1251) y todo tipo de CUE: archivo único, un archivo por pista, EAC, CUE incrustado, cualquier codificación.
- Reproduce CD de audio, imágenes de disco (BIN+CUE, CCD+IMG, NRG, ISO) y discos Blu-ray sin protección.
- Reproducción sin pausas entre pistas, modo de reproducción selectiva con ajustes adicionales, avance y rebobinado, muestra de escaneos y carteles (si los hay).
- Los programas externos utilizados (ffmpeg, ffprobe, MediaInfo, sidplayfp, vgmstream-cli, 7z, cdparanoia) trabajan «entre bastidores».

## 2. Inicio rápido
Arrastre archivos o carpetas a la ventana o pulse los botones correspondientes del panel superior. Un doble clic en una fila o la barra espaciadora inicia la reproducción.

## 3. Iconos del panel superior
- **Archivos** - añadir archivos, CUE e imágenes de disco.
- **Carpeta** - añadir una carpeta (con subcarpetas) o un disco Blu-ray (carpeta BDMV o ISO).
- **CD de audio** - reproducir un disco de la unidad (/dev/sr0, D: etc.).
- **Vaciar** - vaciar la lista y detener la reproducción.
- **FFmpeg** - ruta de FFmpeg: automática, solo carpeta tools, solo PATH, carpeta propia. Solo se acepta una opción que funcione.
- **Comprobar componentes** - qué programas externos se han encontrado.
- **Registro de errores** - el borde es verde si no hay errores y rojo si los hay. Abre el registro (sección 9).
- **Contraer / expandir** - oculta las filas de ajustes y de reproducción selectiva (los botones «Repetir» y «Aleatorio» se quedan), las carátulas y los indicadores de nivel: la ventana se vuelve más estrecha y baja, para pantallas pequeñas. Si bajo lo contraído está activada la reproducción selectiva, el borde del botón es rojo y la pantalla muestra un aviso. En una pantalla pequeña la vista se contrae sola en el primer arranque; después, solo a mano.
- **Ayuda** - este manual.

El botón «Lista» (después de «Carpeta») lee listas M3U, M3U8, PLS, XSPF, JSPF, WPL, ZPL, ASX, WAX, WVX, B4S y MPCPL; se tienen en cuenta las rutas de Windows y las mayúsculas. El botón «Color de luz» (a la derecha de «Comprobar componentes») cambia cíclicamente el brillo: actual (turquesa), cian oscuro, rojo, violeta, blanco, amarillo. Los idiomas del selector se indican con dos letras.

## 4. Ajustes
- **Carga al leer etiquetas:** *Mín.* (un hilo, prioridad baja, pausas; el PC sigue ágil; por defecto), *Med.* (dos hilos, prioridad baja), *Est.* (velocidad máxima). Las etiquetas se guardan en caché en el archivo .mplayer_cache.json de la carpeta personal.
- **Frecuencia de salida:** *Original* (cada pista con su frecuencia; breve pausa al cambiar de frecuencia) o una frecuencia fija de 44,1 a 192 kHz (todo se convierte a una sola frecuencia, transiciones sin pausas).
- **Salida:** Qt, ALSA (aplay) o PulseAudio (pacat); los dos últimos solo en Linux.
- **Formato:** 16 bits, 32 bits o float (coma flotante).
- **Idioma** de la interfaz; la elección se recuerda.
- **Escala de la interfaz** (`UI_SCALE` en `mplayer/settings.py`): se fija a mano: 1.0 es 100% (por defecto), 0.85 es 85%, etc.; 0.85 sirve para portátiles de 1366x768. Actúa al arrancar.
- Volumen 100% - sonido sin cambios; por debajo del 100% el sonido se atenúa en escala cuadrática (el valor en dB se muestra en el indicador).

## 5. Reproducción selectiva
Active el interruptor, marque las partes del archivo (inicio, mitad, final) y la duración: 10, 15, 25, 30 o 50 s. De cada pieza suenan las partes elegidas; las partes que se solapan se unen. Si el modo está activado y no hay ninguna parte marcada, la pieza suena entera enseguida y el interruptor se apaga solo a los 3 segundos. Los botones de rebobinar/avanzar usan la misma lógica para una pieza vecina.

## 6. Botones de reproducción
Los botones no tienen texto; las sugerencias aparecen al pasar el cursor.

- **Anterior / Siguiente** (borde naranja). Clic: pista anterior / siguiente. Mantener más de 2 s: recorrer la lista (al principio despacio, luego más rápido); al soltar suena la fila seleccionada.
- **Rebobinar / Avanzar** (borde amarillo). Menos de 3 s: suenan el inicio, la mitad y el final de la pieza anterior / siguiente y luego la reproducción sigue por la lista. Más de 3 s: avance o rebobinado de la pieza actual mientras se mantiene el botón.
- **Reproducir / pausa** (borde verde), **Detener** (sin borde).
- Si se lleva el cursor fuera del borde del botón y se suelta, la acción en curso se cancela.
- La velocidad de avance se ajusta con las teclas [ y ] o iniciando allplayer --wind 20; el valor permanente es WIND_SPEED en mplayer/settings.py.

## 7. Botones de filtro
Seis filtros: RG (Replay Gain, EBU R128), ORC (Old Recording Cleaner), VCS (Vinyl Crackles Softener), CR (Cassette Restoration), NRS (Noisy Recording Salvage), MP3AS (MP3 Artifact Softener). La cadena de ffmpeg se construye en el orden fijo RG, ORC, VCS, CR, NRS, MP3AS; los botones se pulsan en cualquier orden. Un botón tiene cuatro posiciones. 1) Apagado. 2) Una pulsación - encendido, luz verde (parámetros por defecto). 3) Segunda pulsación - luz amarilla: encendido con parámetros modificados (si se cambiaron ahora o antes; si no, el filtro se apaga). 4) Con el botón «Modo experto» pulsado (el botón rojo semihundido bajo el botón «Siguiente», con su rótulo a la izquierda) la segunda pulsación selecciona el filtro: luz roja y ventana de mandos (actúan los parámetros modificados, si los hay; si no, los de por defecto). Pulsar de nuevo el filtro seleccionado o pulsar otro botón quita la selección: la luz pasa a amarilla si los parámetros se cambiaron; si no, el filtro se apaga. El botón «Modo experto» actúa como una compuerta: al pulsarlo, la cortinilla sobre la ventana de mandos se desliza hacia la izquierda. Mientras no haya filtro seleccionado, la ventana muestra un aviso («bajo su propia responsabilidad»); al elegir un filtro, los mandos lo reemplazan como un tambor que gira de arriba abajo. La ventana muestra 2-3 parámetros dentro de ±50% de los habituales; el cambio se oye tras medio segundo aproximadamente.

## 8. Pantalla, reloj y volumen
- A la izquierda de la pantalla: número de filas de la lista, progreso de la lectura de etiquetas, número de errores y mensajes.
- A la derecha: artista y título, y debajo los datos de MediaInfo: formato, con / sin pérdida, frecuencia, profundidad de bits, canales, tasa de bits y modo (VBR/CBR), tamaño del archivo; álbum, número de pista, año, género, codificador; frecuencia y formato de salida actuales.
- Los indicadores de tiempo y volumen tienen el aspecto de la pantalla y están en la parte inferior derecha de la ventana. El deslizador de tiempo se arrastra o se hace clic en su ranura; el volumen cambia con el deslizador o la rueda del ratón.

Todos los ajustes (filtros y mandos, reproducción selectiva, origen y carpeta, idioma, luz, tamaño de ventana) se guardan al salir; se restaura la lista anterior, salvo los CD.

Los botones «Repetir» y «Aleatorio» (antes del bloque «Reproducción selectiva») funcionan como en los reproductores de equipo y no se estorban. «Repetir» cambia en ciclo: apagado, una pieza (luz verde), toda la lista o el disco (luz amarilla). «Aleatorio» (luz verde): cada pieza suena una vez por vuelta y al acabar la vuelta la reproducción se detiene; junto con repetir la lista, las vueltas siguen sin parar. Repetir una pieza tiene prioridad sobre el orden aleatorio. «Siguiente» y «Anterior» respetan ambos modos: con repetir lista, «Siguiente» en la última pieza pasa a la primera; en orden aleatorio, «Anterior» vuelve a la pieza reproducida antes.

Los botones de filtro están en dos columnas de tres: RG y ORC, VCS y CR, NRS y MP3AS. RG es la nivelación del volumen. Solo se conmuta con el «Modo experto» activado: una pulsación enciende y selecciona RG (luz roja, el mando de la ventana es un conmutador de cuatro posiciones), una segunda pulsación apaga este filtro; un RG encendido pero no seleccionado se marca con luz naranja. Posiciones: 1/R128 - estándar EBU R128 (loudnorm), nivela toda la grabación; 2/DAN - normalización dinámica (dynaudnorm), el mejor compromiso, por defecto; 3/DAN-L - lo mismo, más suave; 4/CMP+DAN - compresor y normalización dinámica, la nivelación más fuerte. Las sugerencias de las posiciones aparecen al pasar el cursor.

Los dos indicadores de nivel (L y R; por defecto barras de LED, las agujas se activan con la constante METER_STYLE en `mplayer/settings.py`) muestran el nivel antes del control de volumen: por defecto el VU clásico (valor medio, inercia de unos 300 ms); el PPM de picos se activa con la constante METER en `mplayer/settings.py`. El color de la escala no depende de la luz de la pantalla.

La sugerencia con la ruta completa del archivo en la lista aparece a los 3 segundos, con el cursor quieto sobre una fila (HOVER_SECONDS en `mplayer/settings.py`).

Las grabaciones multicanal se mezclan a estéreo; constante DOWNMIX en `mplayer/settings.py`: «standard» - mezcla normal, «voice» - centro más fuerte (voz más clara).

Para auriculares, HEADPHONES: «crossfeed» (mezcla parcial de los canales) o «earwax» (ampliación de la imagen); apagado por defecto. Actúa desde la pista siguiente. «hrir» - altavoces virtuales (un ajuste especial basado en una base de datos psicoacústicos): HRIR_DIR es la carpeta con archivos como `*_distcm_300_el_0_az_30.wav`. Use la versión anechoic (anecoica). HRIR_EARS - números de canal del oído izquierdo y derecho en el archivo (por defecto 0 y 1), HRIR_GAIN - ganancia, dB. El estéreo suena como dos altavoces a ±30°, las grabaciones multicanal como 5.1. Solo para auriculares.

Los filtros se cambian al vuelo sin cortes en el sonido: el cambio se oye tras medio segundo aproximadamente. En el siguiente inicio la reproducción continúa desde donde se cerró el programa (RESUME en `mplayer/settings.py`).

## 9. Registro de errores
Muestra los errores de lectura y reproducción. El brillo del botón es rojo si hay errores en el registro. **Guardar registro** lo escribe en un archivo de texto. **Borrar registro** elimina las entradas y el brillo del botón pasa a verde. Vaciar la lista de música no borra el registro.

## 10. Vista de la lista
- **Lista** (vista fija): n.º, título, artista, álbum, duración; el tercio derecho de la ventana muestra escaneos de discos y carteles del álbum o artista actual. Se buscan en la carpeta del álbum y en las subcarpetas Scans, Covers, Artwork, Arts, Booklet, Posters, Сканы, Обложки, Афиши; para CD1/CD2, también un nivel más arriba; si el álbum no tiene imágenes, en la carpeta del artista. Una imagen se muestra fija; varias cambian cada 10 s (un clic las pasa a mano).
- Clic derecho en una fila: «Reproducir» e «Información del archivo» (informe completo de MediaInfo).

## 11. Atajos
Espacio - reproducir / pausa. *[* y *]* - velocidad de avance. Doble clic - reproducir la pieza seleccionada. La rueda del ratón funciona solo en la lista de música, en los mandos de los filtros y en el control de volumen.

## 12. Limitaciones
- No se admiten discos con protección contra copia. No se admiten MDS/MDF, CHD, CD+G ni .toc de cdrdao.
- La salida es siempre estéreo: las grabaciones multicanal se mezclan a dos canales. Los SID suenan 3 minutos.
- Los mensajes de los programas externos y la ventana «Información del archivo» no se traducen.
