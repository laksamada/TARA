"""Select the active language of the offline HyperFrames project."""
import argparse
from cues import HERE,TOTAL

def write(language,rough=False):
    assert language in TOTAL
    duration=TOTAL[language]
    audio=f"voice/{language}.mp3" if rough else f"mix/{language}.wav"
    if not (HERE/audio).is_file():
        raise SystemExit("Prepare the mix or select --rough.")
    lead=".2" if rough else "0"
    markup=f'''<!doctype html>
<html lang="{language}">
<head>
<meta charset="utf-8">
<title>Tara · IT Ticket Resolution Engine</title>
<style>
@font-face{{font-family:Inter;src:url("assets/fonts/inter.woff2") format("woff2");font-weight:100 900;font-display:block}}
@font-face{{font-family:Code;src:url("assets/fonts/code.woff2") format("woff2");font-weight:300 700;font-display:block}}
html,body{{background:#faf9f6;width:1920px;height:1080px;overflow:hidden;margin:0}}
#root{{position:relative;isolation:isolate;width:1920px;height:1080px}}
canvas{{display:block;width:1920px;height:1080px}}
</style>
<script src="assets/gsap.min.js"></script>
</head>
<body>
<main id="root" data-composition-id="main" data-start="0" data-width="1920" data-height="1080" data-duration="{duration}">
<canvas id="picture" class="clip" data-start="0" data-duration="{duration}" data-track-index="1" width="1920" height="1080" aria-label="Tara · IT Ticket Resolution Engine"></canvas>
<audio id="sound" class="clip" data-start="{lead}" data-track-index="2" data-duration="{duration-float(lead):g}" data-volume="1" src="{audio}"></audio>
</main>
<script src="assets/cues.js"></script>
<script src="assets/tara.js"></script>
<script src="studio.js"></script>
<script src="story.js"></script>
</body>
</html>
'''
    (HERE/"index.html").write_text(markup,encoding="utf8")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("language",choices=TOTAL)
    p.add_argument("--rough",action="store_true")
    a=p.parse_args()
    write(a.language,a.rough)
