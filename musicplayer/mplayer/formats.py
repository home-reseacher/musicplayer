"""Список известных расширений. Каждое расширение жёстко привязано к способу
воспроизведения - никакого угадывания. Список можно дополнять здесь."""

# ffplay играет напрямую
DIRECT = set("""
mp1 mp2 mp3 mpga alac aac m4a m4b mp4a adts ac3 eac3 ec3 dts dtshd thd mlp truehd
flac wav wave bwf rf64 w64 aif aiff aifc au snd caf ogg oga opus spx weba webm mka
wma asf ape wv mpc mp+ mpp tta tak shn ofr als ra ram rm amr awb 3ga gsm qcp
voc 8svx iff oma aa3 at3 dsf dff sbc aptx
""".split())

# ffplay, собранный с libopenmpt и libgme (в "full"-сборках они обычно есть)
TRACKER = set("mod xm s3m it mptm stm mtm 669 med okt far ult amf dbm dmf ptm psm umx".split())
GAME_ME = set("ay gbs gym hes kss nsf nsfe sap spc vgm vgz".split())

# без заголовка: считаются PCM 16 бит, 44100 Гц, стерео
HEADERLESS = {"pcm", "raw"}
# сначала конвертируются во временный WAV, затем играются ffplay
SID = set("sid psid".split())
VGMSTREAM = set("adx hca brstm bcstm bfstm fsb wem vag xwb at9".split())

PLAYABLE = {"." + e for e in DIRECT | TRACKER | GAME_ME | SID | VGMSTREAM
                            | HEADERLESS}

# контейнеры: разворачиваются в список дорожек
PLAYLISTS = {".cue"}
IMAGES = {".iso", ".ccd", ".nrg"}
# списки воспроизведения: только по явному выбору, из папок не подбираются
PLAYLIST_FILES = {".m3u", ".m3u8", ".pls", ".xspf", ".jspf", ".wpl", ".zpl", ".asx", ".wax",
                  ".wvx", ".b4s", ".mpcpl", ".fpl"}

ALL_KNOWN = PLAYABLE | PLAYLISTS | IMAGES | PLAYLIST_FILES
