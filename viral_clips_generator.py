import os, re, json, shutil, subprocess, textwrap, threading, tkinter as tk
from tkinter import ttk, filedialog, messagebox

APP="Viral Clips Generator"
OUT=os.path.join(os.path.expanduser("~"),"ViralClips")
STYLES=["Pantalla completa (recortar)","Marco negro con títulos (estilo TikTok)"]

def ffmpeg_path():
    p=shutil.which("ffmpeg")
    if p: return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()

def download_video(url, out, log):
    import yt_dlp
    log("Descargando video...")
    os.makedirs(out,exist_ok=True)
    opts={"format":"bv*+ba/b","merge_output_format":"mp4","ffmpeg_location":ffmpeg_path(),
          "outtmpl":os.path.join(out,"source.%(ext)s"),"noplaylist":True,"quiet":True}
    with yt_dlp.YoutubeDL(opts) as y: y.download([url])
    for f in os.listdir(out):
        if f.startswith("source.") and f.lower().endswith((".mp4",".mkv",".webm",".mov")):
            return os.path.join(out,f)
    raise RuntimeError("No se encontró el video descargado.")

def transcribe(video, log):
    from faster_whisper import WhisperModel
    log("Cargando IA de voz. La primera vez puede tardar...")
    model=WhisperModel("small",device="cpu",compute_type="int8")
    log("Transcribiendo audio...")
    segs,info=model.transcribe(video,beam_size=5,vad_filter=True)
    rows=[{"start":float(s.start),"end":float(s.end),"text":s.text.strip()} for s in segs if s.text.strip()]
    if not rows: raise RuntimeError("No se detectó voz.")
    return rows,info.language

def score(text):
    words=re.findall(r"\b[\w']+\b",text.lower())
    triggers=set("secret mistake never always incredible crazy important truth why how best worst money problem learned imagine shocking amazing pero nunca siempre secreto error increíble importante verdad cómo mejor peor dinero problema aprendí".split())
    return sum(w in triggers for w in words)*2 + (text.count("?")+text.count("¿"))*1.4 + min(len(words)/28,1.5)

def find_clips(segs, seconds, limit):
    duration=segs[-1]["end"]; candidates=[]; start=0
    while start<duration:
        end=min(start+seconds,duration)
        parts=[s for s in segs if s["end"]>start and s["start"]<end]
        text=" ".join(s["text"] for s in parts)
        speech=sum(max(0,min(s["end"],end)-max(s["start"],start)) for s in parts)
        if speech>=min(8,seconds*.35) and len(text.split())>=18:
            density=min(len(text.split())/max(end-start,1),4)
            candidates.append({"start":start,"end":end,"text":text,
                               "score":score(text)+density*2+min(speech/max(end-start,1),1)})
        start+=8
    candidates.sort(key=lambda x:x["score"],reverse=True)
    chosen=[]
    for c in candidates:
        if all(abs(c["start"]-x["start"])>=seconds*.65 for x in chosen): chosen.append(c)
        if len(chosen)>=limit: break
    return sorted(chosen,key=lambda x:x["start"])

def stamp(t):
    ms=int(round(t*1000)); h,ms=divmod(ms,3600000); m,ms=divmod(ms,60000); s,ms=divmod(ms,1000)
    return f"{h:02}:{m:02}:{s:02},{ms:03}"

def write_srt(segs,a,b,path):
    lines=[]; n=1
    for s in segs:
        x,y=max(s["start"],a),min(s["end"],b)
        if y<=x: continue
        lines += [str(n),f"{stamp(x-a)} --> {stamp(y-a)}",s["text"],""]; n+=1
    open(path,"w",encoding="utf-8").write("\n".join(lines))

FONT_CANDIDATES=[
    r"C:\Windows\Fonts\arialbd.ttf", r"C:\Windows\Fonts\segoeuib.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
]

def bold_font():
    for f in FONT_CANDIDATES:
        if os.path.isfile(f): return f
    return None

def ff_path(p):
    """Escapa una ruta para usarla dentro de un filtro de FFmpeg (también en Windows)."""
    return "'" + p.replace("\\","/").replace(":","\\:").replace("'","") + "'"

def hook_from_text(text, max_words=9):
    """Toma la primera frase del clip como titular si el usuario no escribió uno."""
    first=re.split(r"(?<=[.!?¿¡])\s+",text.strip())[0]
    words=first.split()
    hook=" ".join(words[:max_words])
    return hook.rstrip(",;:")+("..." if len(words)>max_words else "")

def text_block(lines_text, y_center, out, tag, font, size=72, max_chars=22):
    """Devuelve filtros drawtext: líneas centradas, blancas, en negrita (estilo TikTok)."""
    lines=textwrap.wrap(lines_text.upper(),max_chars) or []
    if not lines: return []
    gap=int(size*1.18); top=int(y_center-gap*len(lines)/2)
    filters=[]
    for i,line in enumerate(lines):
        tf=os.path.join(out,f"_{tag}_{i}.txt")
        open(tf,"w",encoding="utf-8").write(line)
        f=f"drawtext=textfile={ff_path(tf)}:fontcolor=white:fontsize={size}:x=(w-text_w)/2:y={top+i*gap}"
        if font: f+=f":fontfile={ff_path(font)}"
        filters.append(f)
    return filters

def letterbox_filter(c,srt,out,n,top,bottom,burn):
    W,H=1080,1920
    vh=608                       # 16:9 a lo ancho de 1080
    vy=(H-vh)//2                 # video centrado, como en el ejemplo
    vf=[f"scale={W}:{vh}:force_original_aspect_ratio=decrease",
        f"pad={W}:{vh}:(ow-iw)/2:(oh-ih)/2:black",
        f"pad={W}:{H}:0:{vy}:black","setsar=1"]
    font=bold_font()
    top=top.strip() or hook_from_text(c["text"])
    vf+=text_block(top, vy-150, out, f"c{n}t", font)
    if burn:
        # Subtítulos justo debajo del video; el texto inferior baja un poco.
        style=("Fontname=Arial,Fontsize=11,Bold=1,PrimaryColour=&H0000FFFF,"
               "OutlineColour=&H00000000,BorderStyle=1,Outline=1,Shadow=0,Alignment=2,MarginV=60")
        vf.append(f"subtitles={ff_path(srt)}:original_size={W}x{H}:force_style='{style}'")
        vf+=text_block(bottom, vy+vh+420, out, f"c{n}b", font)
    else:
        vf+=text_block(bottom, vy+vh+200, out, f"c{n}b", font)
    return ",".join(vf)

def render(ffmpeg,video,c,segs,n,out,burn,style="crop",top="",bottom=""):
    mp4=os.path.join(out,f"clip_{n:02}.mp4"); srt=os.path.join(out,f"clip_{n:02}.srt")
    write_srt(segs,c["start"],c["end"],srt)
    if style=="letterbox":
        vf=letterbox_filter(c,srt,out,n,top,bottom,burn)
    else:
        vf="scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920"
        if burn: vf += ",subtitles="+ff_path(srt)
    cmd=[ffmpeg,"-y","-ss",str(c["start"]),"-i",video,"-t",str(c["end"]-c["start"]),
         "-vf",vf,"-c:v","libx264","-preset","veryfast","-crf","23","-r","30",
         "-c:a","aac","-b:a","128k","-movflags","+faststart",mp4]
    p=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding="utf-8",errors="replace")
    for f in os.listdir(out):
        if f.startswith(f"_c{n}") and f.endswith(".txt"):
            try: os.remove(os.path.join(out,f))
            except OSError: pass
    if p.returncode: raise RuntimeError("FFmpeg no pudo crear el clip:\n"+p.stderr[-1000:])
    return mp4,srt

class App:
 def __init__(self,root):
    self.root=root; root.title(APP); root.geometry("760x720"); root.minsize(660,640)
    self.url=tk.StringVar(); self.file=tk.StringVar(); self.length=tk.IntVar(value=35)
    self.count=tk.IntVar(value=5); self.burn=tk.BooleanVar(value=False)
    self.style=tk.StringVar(value=STYLES[1]); self.top=tk.StringVar(); self.bottom=tk.StringVar()
    frame=ttk.Frame(root,padding=18); frame.pack(fill="both",expand=True)
    ttk.Label(frame,text=APP,font=("Segoe UI",20,"bold")).pack(anchor="w")
    ttk.Label(frame,text="Convierte videos en clips verticales automáticamente.").pack(anchor="w",pady=(2,14))
    box=ttk.LabelFrame(frame,text="Video de YouTube (enlace)",padding=10); box.pack(fill="x",pady=5)
    ttk.Entry(box,textvariable=self.url).pack(fill="x")
    box2=ttk.LabelFrame(frame,text="O selecciona un video de tu computadora",padding=10); box2.pack(fill="x",pady=5)
    row=ttk.Frame(box2); row.pack(fill="x")
    ttk.Entry(row,textvariable=self.file).pack(side="left",fill="x",expand=True)
    ttk.Button(row,text="Examinar",command=self.browse).pack(side="left",padx=6)
    opts=ttk.LabelFrame(frame,text="Configuración",padding=10); opts.pack(fill="x",pady=5)
    row=ttk.Frame(opts); row.pack(anchor="w")
    ttk.Label(row,text="Duración:").pack(side="left")
    ttk.Combobox(row,textvariable=self.length,values=[15,20,30,35,45,60],width=6,state="readonly").pack(side="left",padx=6)
    ttk.Label(row,text="Cantidad máxima:").pack(side="left",padx=(14,0))
    ttk.Combobox(row,textvariable=self.count,values=[3,5,8,10],width=6,state="readonly").pack(side="left",padx=6)
    row=ttk.Frame(opts); row.pack(anchor="w",pady=(8,0))
    ttk.Label(row,text="Estilo:").pack(side="left")
    ttk.Combobox(row,textvariable=self.style,values=STYLES,width=44,state="readonly").pack(side="left",padx=6)
    grid=ttk.Frame(opts); grid.pack(fill="x",pady=(8,0)); grid.columnconfigure(1,weight=1)
    ttk.Label(grid,text="Texto superior:").grid(row=0,column=0,sticky="w")
    ttk.Entry(grid,textvariable=self.top).grid(row=0,column=1,sticky="ew",padx=6,pady=2)
    ttk.Label(grid,text="Texto inferior:").grid(row=1,column=0,sticky="w")
    ttk.Entry(grid,textvariable=self.bottom).grid(row=1,column=1,sticky="ew",padx=6,pady=2)
    ttk.Label(opts,text="Si dejas vacío el texto superior, se usa la primera frase de cada clip.",foreground="#666").pack(anchor="w")
    ttk.Checkbutton(opts,text="Incrustar subtítulos (opcional)",variable=self.burn).pack(anchor="w",pady=6)
    self.btn=ttk.Button(frame,text="ANALIZAR Y GENERAR CLIPS",command=self.start); self.btn.pack(fill="x",pady=10,ipady=7)
    self.status=tk.StringVar(value="Listo."); ttk.Label(frame,textvariable=self.status,wraplength=680).pack(anchor="w")
    self.logbox=tk.Text(frame,height=10,state="disabled",wrap="word"); self.logbox.pack(fill="both",expand=True,pady=6)
    ttk.Label(frame,text="Utiliza únicamente videos propios o con permiso de reutilización.",foreground="#9a5b00").pack(anchor="w")
 def browse(self):
    p=filedialog.askopenfilename(filetypes=[("Videos","*.mp4 *.mov *.mkv *.webm *.avi"),("Todos","*.*")])
    if p:self.file.set(p)
 def log(self,msg): self.root.after(0,self._log,msg)
 def _log(self,msg):
    self.status.set(msg); self.logbox.configure(state="normal"); self.logbox.insert("end",msg+"\n"); self.logbox.see("end"); self.logbox.configure(state="disabled")
 def start(self):
    if not self.file.get().strip() and not self.url.get().strip():
        messagebox.showwarning(APP,"Selecciona un video o pega un enlace."); return
    self.btn.configure(state="disabled"); threading.Thread(target=self.work,daemon=True).start()
 def work(self):
    try:
        os.makedirs(OUT,exist_ok=True); ff=ffmpeg_path(); video=self.file.get().strip()
        if not video: video=download_video(self.url.get().strip(),OUT,self.log)
        segs,lang=transcribe(video,self.log); self.log("Idioma detectado: "+str(lang)+". Buscando momentos...")
        clips=find_clips(segs,self.length.get(),self.count.get())
        if not clips: raise RuntimeError("No se encontraron segmentos hablados suficientes.")
        report=[]
        for i,c in enumerate(clips,1):
            self.log(f"Creando clip {i}/{len(clips)}...")
            style="letterbox" if self.style.get()==STYLES[1] else "crop"
            mp4,srt=render(ff,video,c,segs,i,OUT,self.burn.get(),style,self.top.get(),self.bottom.get())
            report.append({"video":mp4,"subtitles":srt,"start":c["start"],"end":c["end"],"score":round(c["score"],2),"text":c["text"]})
        with open(os.path.join(OUT,"clips_report.json"),"w",encoding="utf-8") as f: json.dump({"language":lang,"clips":report},f,ensure_ascii=False,indent=2)
        self.log(f"Terminado: {len(report)} clips en {os.path.abspath(OUT)}")
        self.root.after(0,lambda:messagebox.showinfo(APP,"Clips creados en:\n"+os.path.abspath(OUT)))
    except Exception as e:
        self.log("ERROR: "+str(e)); self.root.after(0,lambda:messagebox.showerror(APP,str(e)))
    finally:self.root.after(0,lambda:self.btn.configure(state="normal"))

if __name__=="__main__":
 root=tk.Tk()
 try: ttk.Style().theme_use("vista")
 except: pass
 App(root); root.mainloop()
