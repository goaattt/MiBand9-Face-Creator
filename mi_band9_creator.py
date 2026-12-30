import base64, json, shutil, subprocess, sys, tempfile, time, urllib.request, xml.etree.ElementTree as ET, re
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, colorchooser
from PIL import Image, ImageDraw, ImageFont, ImageTk

W, H = 192, 490
APP = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
ASSETS = APP / "assets"
ASSETS.mkdir(exist_ok=True)

def num(v, default=0):
    try: return float(v)
    except: return float(default)

def boolean(v):
    return v if isinstance(v, bool) else str(v).lower() in ("true", "1", "yes", "on")

class Creator:
    def __init__(self, root):
        self.root=root; root.title("Mi Band 9 Face Creator v6")
        root.geometry("1120x760"); root.minsize(900,650); root.configure(bg="#101722")
        self.bg="#000000"; self.items=[]; self.selected=None; self.next_id=1; self.drag=None
        self.motifs=[{"name":"Style 1","background":self.bg,"items":[]}]; self.motif_index=0
        self.aod={"enabled":False,"background":"#000000","items":[]}
        self.editing_aod=False
        self.build_ui(); self.draw(); self.refresh_motifs()

    def build_ui(self):
        top=tk.Frame(self.root,bg="#172335"); top.pack(fill="x")
        tk.Label(top,text="Mi Band 9 Face Creator",fg="white",bg="#172335",
                 font=("Segoe UI",15,"bold")).pack(side="left",padx=12,pady=10)
        for t,fn in [("Load JSON",self.load),("Save JSON",self.save),("Export .FACE",self.export)]:
            tk.Button(top,text=t,command=fn,bg="#285b91",fg="white",relief="flat").pack(side="right",padx=5,pady=8)
        body=tk.Frame(self.root,bg="#101722"); body.pack(fill="both",expand=True)
        left=tk.Frame(body,bg="#192536",width=190); left.pack(side="left",fill="y"); left.pack_propagate(False)
        tk.Label(left,text="ADD ELEMENT",bg="#192536",fg="#c7d4e5").pack(pady=8)
        for t,k in [("Date","date"),("Time","time"),("HH:MM:SS","timeSec"),("Battery","battery"),("Steps","steps"),("Text","text"),("Image","image")]:
            tk.Button(left,text=t,command=lambda x=k:self.add(x),bg="#293c53",fg="white",relief="flat").pack(fill="x",padx=8,pady=3)
        tk.Label(left,text="LAYERS",bg="#192536",fg="#c7d4e5").pack(pady=(15,5))
        self.layers=tk.Listbox(left,bg="#101722",fg="white",height=12,selectbackground="#285b91",borderwidth=0)
        self.layers.pack(fill="x",padx=8); self.layers.bind("<<ListboxSelect>>",self.layer_select)
        for t,fn in [("Duplicate",self.duplicate),("Delete",self.delete),("Background color",self.background),("Clear all",self.clear)]:
            tk.Button(left,text=t,command=fn,bg="#293c53",fg="white",relief="flat").pack(fill="x",padx=8,pady=3)
        tk.Label(left,text="FACE STYLES",bg="#192536",fg="#c7d4e5").pack(pady=(13,5))
        self.motif_list=tk.Listbox(left,bg="#101722",fg="white",height=5,selectbackground="#285b91",borderwidth=0)
        self.motif_list.pack(fill="x",padx=8)
        self.motif_list.bind("<<ListboxSelect>>",self.motif_select)
        for t,fn in [("＋ New style",self.add_motif),("Rename",self.rename_motif),
                     ("Delete style",self.delete_motif)]:
            tk.Button(left,text=t,command=fn,bg="#293c53",fg="white",relief="flat").pack(fill="x",padx=8,pady=2)
        tk.Label(left,text="EDIT MODE",bg="#192536",fg="#c7d4e5").pack(pady=(13,5))
        self.mode_label=tk.StringVar(value="Main screen")
        tk.Button(left,text="Main screen",command=self.edit_main,bg="#285b91",fg="white",relief="flat").pack(fill="x",padx=8,pady=2)
        tk.Button(left,text="Edit AOD",command=self.edit_aod,bg="#293c53",fg="white",relief="flat").pack(fill="x",padx=8,pady=2)
        self.aod_enabled_var=tk.BooleanVar(value=False)
        tk.Checkbutton(left,text="Include AOD in .face",variable=self.aod_enabled_var,
                       command=self.toggle_aod,bg="#192536",fg="white",selectcolor="#101722",
                       activebackground="#192536",activeforeground="white").pack(anchor="w",padx=8,pady=4)
        mid=tk.Frame(body,bg="#101722"); mid.pack(side="left",fill="both",expand=True)
        self.preview_title=tk.Label(mid,text="MAIN SCREEN · 192 × 490 px",bg="#101722",fg="#c7d4e5")
        self.preview_title.pack(pady=10)
        self.scale=1.35
        self.canvas=tk.Canvas(mid,width=int(W*self.scale),height=int(H*self.scale),bg="#0b1018",highlightthickness=0)
        self.canvas.pack(); self.canvas.bind("<Button-1>",self.down); self.canvas.bind("<B1-Motion>",self.move); self.canvas.bind("<ButtonRelease-1>",self.up)
        tk.Label(mid,text="Drag an element to move it. Use the blue handle to resize.",bg="#101722",fg="#9eafc5").pack(pady=8)
        right=tk.Frame(body,bg="#192536",width=230); right.pack(side="right",fill="y"); right.pack_propagate(False)
        tk.Label(right,text="PROPERTIES",bg="#192536",fg="#c7d4e5").pack(pady=10)
        self.props=tk.Frame(right,bg="#192536"); self.props.pack(fill="both",padx=8)
        self.status=tk.StringVar(value="Ready.")
        tk.Label(self.root,textvariable=self.status,bg="#172335",fg="#c7d4e5",anchor="w").pack(fill="x",side="bottom",ipady=5)

    def snapshot_motif(self):
        return {"name":self.motifs[self.motif_index]["name"],"background":self.bg,
                "items":[{k:v for k,v in x.items() if not k.startswith("_")} for x in self.items]}

    def store_current_motif(self):
        if self.editing_aod:
            self.aod["background"]=self.bg
            self.aod["items"]=[{k:v for k,v in x.items() if not k.startswith("_")} for x in self.items]
            return
        if not self.motifs: return
        self.motifs[self.motif_index]=self.snapshot_motif()

    def edit_main(self):
        if self.editing_aod:
            self.store_current_motif()
            self.editing_aod=False
            m=self.motifs[self.motif_index]
            self.bg=m.get("background","#000000")
            self.items=[dict(x) for x in m.get("items",[])]
        self.mode_label.set("Main screen")
        self.preview_title.config(text="MAIN SCREEN · 192 × 490 px")
        self.update_layers(); self.update_props(); self.draw()

    def edit_aod(self):
        if not self.editing_aod:
            self.store_current_motif()
            self.editing_aod=True
            self.bg=self.aod.get("background","#000000")
            self.items=[dict(x) for x in self.aod.get("items",[])]
        self.mode_label.set("AOD screen")
        self.preview_title.config(text="ALWAYS-ON DISPLAY · 192 × 490 px")
        self.update_layers(); self.update_props(); self.draw()

    def toggle_aod(self):
        self.aod["enabled"]=bool(self.aod_enabled_var.get())
        self.status.set("AOD will be included in the single .face file." if self.aod["enabled"] else "Exporting without AOD.")

    def refresh_motifs(self):
        if not hasattr(self,"motif_list"): return
        self.motif_list.delete(0,"end")
        for n,m in enumerate(self.motifs):
            self.motif_list.insert("end",f"{n+1}. {m.get('name',f'Motyw {n+1}')}")
        if self.motifs:
            self.motif_list.selection_clear(0,"end")
            self.motif_list.selection_set(self.motif_index)
            self.motif_list.activate(self.motif_index)

    def switch_motif(self,index):
        if index<0 or index>=len(self.motifs): return
        self.store_current_motif()
        self.editing_aod=False
        self.mode_label.set("Main screen")
        self.preview_title.config(text="MAIN SCREEN · 192 × 490 px")
        self.motif_index=index
        m=self.motifs[index]
        self.bg=m.get("background","#000000")
        self.items=[dict(x) for x in m.get("items",[])]
        self.selected=None; self.drag=None
        self.update_layers(); self.update_props(); self.draw(); self.refresh_motifs()
        self.status.set(f"Editing: {m.get('name',f'Style {index+1}')}")

    def motif_select(self,event=None):
        selection=self.motif_list.curselection()
        if selection and selection[0]!=self.motif_index:
            self.switch_motif(selection[0])

    def add_motif(self):
        if self.editing_aod:self.edit_main()
        self.store_current_motif()
        base=self.motifs[self.motif_index]
        new={"name":f"Style {len(self.motifs)+1}","background":base["background"],
             "items":[dict(x) for x in base["items"]]}
        # Copying a motif gives a useful starting point; each motif can then be edited independently.
        self.motifs.append(new)
        self.motif_index=len(self.motifs)-1
        self.bg=new["background"]; self.items=[dict(x) for x in new["items"]]
        self.selected=None
        self.refresh_motifs(); self.update_layers(); self.update_props(); self.draw()
        self.status.set("Style added. Changes to this style will not affect the others.")

    def rename_motif(self):
        if self.editing_aod:self.edit_main()
        if not self.motifs: return
        current=self.motifs[self.motif_index].get("name","Style")
        name=simpledialog.askstring("Style name","Enter a name:",initialvalue=current)
        if name and name.strip():
            self.motifs[self.motif_index]["name"]=name.strip()
            self.refresh_motifs()

    def delete_motif(self):
        if self.editing_aod:self.edit_main()
        if len(self.motifs)<=1:
            messagebox.showwarning("Styles","The project must contain at least one style.")
            return
        name=self.motifs[self.motif_index].get("name","Style")
        if not messagebox.askyesno("Delete style",f"Delete “{name}”?"): return
        self.motifs.pop(self.motif_index)
        self.motif_index=max(0,self.motif_index-1)
        m=self.motifs[self.motif_index]
        self.bg=m.get("background","#000000"); self.items=[dict(x) for x in m.get("items",[])]
        self.selected=None
        self.refresh_motifs(); self.update_layers(); self.update_props(); self.draw()

    def add(self,k):
        defaults={"date":"12/28/2026","time":"12:34","timeSec":"12:34:56","battery":"85","steps":"5420","text":"Your text"}
        i={"id":self.next_id,"type":k,"x":35,"y":140+len(self.items)*12,"w":110,"h":28,"text":defaults.get(k,""),
           "fontSize":18,"color":"#ffffff","bold":False,"rotation":0,"fontPath":"","src":""}
        self.next_id+=1
        if k=="text":
            t=simpledialog.askstring("Text","Enter text:",initialvalue=i["text"])
            if t is None:return
            i["text"]=t
        if k=="image":
            p=filedialog.askopenfilename(filetypes=[("Images","*.png *.jpg *.jpeg")])
            if not p:return
            dest=ASSETS/f"image_{i['id']}{Path(p).suffix.lower()}"; shutil.copy2(p,dest); i["src"]=str(dest)
            with Image.open(dest) as im:i["w"],i["h"]=im.size
        self.items.append(i); self.select(i["id"])

    def normalize(self,r,n,project_dir):
        k={"time_sec":"timeSec","timeShort":"time"}.get(r.get("type","text"),r.get("type","text"))
        i={"id":int(num(r.get("id",n+1),n+1)),"type":k,"x":num(r.get("x",20)),"y":num(r.get("y",20)),
           "w":max(1,num(r.get("w",100),100)),"h":max(1,num(r.get("h",28),28)),
           "text":str(r.get("text","")),"fontSize":max(6,num(r.get("fontSize",r.get("size",18)),18)),
           "color":r.get("color","#ffffff"),"bold":boolean(r.get("bold",False)),
           "rotation":num(r.get("rotation",0)),"fontPath":str(r.get("fontPath", "")),"src":""}
        src=r.get("src") or r.get("path") or ""
        if isinstance(src,str) and src.startswith("data:image/"):
            head,data=src.split(",",1); ext=".jpg" if "jpeg" in head else ".png"
            dest=ASSETS/f"import_{i['id']}{ext}"; dest.write_bytes(base64.b64decode(data)); i["src"]=str(dest)
        elif src:
            sp=Path(src); candidates=[sp,project_dir/sp,project_dir/"assets"/sp.name]
            found=next((x for x in candidates if x.exists()),None)
            if found:
                dest=ASSETS/f"import_{i['id']}{found.suffix.lower()}"
                if found.resolve()!=dest.resolve():shutil.copy2(found,dest)
                i["src"]=str(dest)
        return i

    def load(self):
        p=filedialog.askopenfilename(filetypes=[("JSON project","*.json")])
        if not p:return
        try:
            d=json.loads(Path(p).read_text(encoding="utf-8-sig"))
            if d.get("format") not in ("MiBand9WallpaperCreatorProject","MiBand9PythonCreator") or not isinstance(d.get("items"),list):
                raise ValueError("Unknown project format or missing items list.")
            if isinstance(d.get("motifs"),list) and d["motifs"]:
                loaded=[]
                for mi,m in enumerate(d["motifs"]):
                    raw=m.get("items",[])
                    loaded.append({"name":m.get("name",f"Style {mi+1}"),
                                   "background":m.get("background","#000000"),
                                   "items":[self.normalize(x,n,Path(p).parent) for n,x in enumerate(raw)]})
                self.motifs=loaded
                self.motif_index=max(0,min(int(num(d.get("active_motif",0))),len(loaded)-1))
                current=self.motifs[self.motif_index]
                self.bg=current["background"]; self.items=[dict(x) for x in current["items"]]
            else:
                self.items=[self.normalize(x,n,Path(p).parent) for n,x in enumerate(d["items"])]
                self.bg=d.get("background","#000000")
                self.motifs=[{"name":"Style 1","background":self.bg,"items":[dict(x) for x in self.items]}]
                self.motif_index=0
            all_ids=[x["id"] for m in self.motifs for x in m["items"]]
            raw_aod=d.get("aod",{})
            self.aod={"enabled":boolean(raw_aod.get("enabled",False)),
                      "background":raw_aod.get("background","#000000"),
                      "items":[self.normalize(x,n,Path(p).parent) for n,x in enumerate(raw_aod.get("items",[]))]}
            all_ids += [x["id"] for x in self.aod["items"]]
            self.next_id=max(all_ids+[0])+1
            self.editing_aod=False
            self.aod_enabled_var.set(self.aod["enabled"])
            self.mode_label.set("Main screen")
            self.preview_title.config(text="MAIN SCREEN · 192 × 490 px")
            self.select(None); self.refresh_motifs()
            self.status.set(f"Loaded {len(self.motifs)} styles and AOD settings.")
            messagebox.showinfo("JSON","Projekt wczytany. Zachowano wszystkie motywy.")
        except Exception as e:messagebox.showerror("JSON error",str(e))

    def save(self):
        p=filedialog.asksaveasfilename(defaultextension=".json",filetypes=[("JSON project","*.json")])
        if not p:return
        self.store_current_motif()
        d={"format":"MiBand9PythonCreator","version":4,"device":"Xiaomi Smart Band 9","width":W,"height":H,
           "background":self.bg,"items":[{k:v for k,v in x.items() if not k.startswith("_")} for x in self.items],
           "active_motif":self.motif_index,"motifs":self.motifs,"aod":self.aod}
        Path(p).write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding="utf-8"); self.status.set("Saved JSON project with styles.")

    def select(self,ident):
        self.selected=next((x for x in self.items if x["id"]==ident),None); self.update_layers(); self.update_props(); self.draw()

    def update_layers(self):
        self.layers.delete(0,"end")
        for i in reversed(self.items):
            label={"date":"Date (live)","time":"Time (live)","timeSec":"HH:MM:SS (live)","battery":"Battery (live)","steps":"Steps (live)","image":"Image","text":"Text"}.get(i["type"],i["type"])
            self.layers.insert("end",f"{label} #{i['id']}")
            if self.selected and i["id"]==self.selected["id"]:self.layers.selection_set("end")

    def layer_select(self,e=None):
        s=self.layers.curselection()
        if s:self.select(self.items[len(self.items)-1-s[0]]["id"])

    def update_props(self):
        for w in self.props.winfo_children():w.destroy()
        if not self.selected:
            tk.Label(self.props,text="Select an element.",bg="#192536",fg="#aab9cc").pack();return
        i=self.selected; self.vars={}
        for label,key in [("X","x"),("Y","y"),("Width","w"),("Height","h"),("Font size","fontSize"),("Rotation (degrees)","rotation"),("Text","text")]:
            tk.Label(self.props,text=label,bg="#192536",fg="#c7d4e5").pack(anchor="w",pady=(5,0))
            v=tk.StringVar(value=str(i.get(key,"")));self.vars[key]=v
            tk.Entry(self.props,textvariable=v,bg="#101722",fg="white",insertbackground="white").pack(fill="x")
        tk.Button(self.props,text="Text color",command=lambda:self.pick_color(i),bg="#293c53",fg="white").pack(fill="x",pady=4)
        tk.Button(self.props,text="Choose font…",command=lambda:self.pick_font(i),bg="#293c53",fg="white").pack(fill="x",pady=4)
        tk.Label(self.props,text=(Path(i.get("fontPath","")).name if i.get("fontPath") else "Font: default"),bg="#192536",fg="#9eafc5",wraplength=200).pack()
        tk.Button(self.props,text="Apply",command=self.apply_props,bg="#285b91",fg="white").pack(fill="x",pady=4)

    def apply_props(self):
        if not self.selected:return
        try:
            for k,v in self.vars.items():self.selected[k]=v.get() if k=="text" else num(v.get())
            self.selected["w"]=max(1,self.selected["w"]);self.selected["h"]=max(1,self.selected["h"])
            self.draw()
        except Exception as e:messagebox.showerror("Properties",str(e))

    def pick_font(self,i):
        p=filedialog.askopenfilename(title="Choose font file",filetypes=[("TrueType/OpenType fonts","*.ttf *.otf"),("All files","*.*")],initialdir="C:/Windows/Fonts" if Path("C:/Windows/Fonts").exists() else None)
        if p:
            try:
                ImageFont.truetype(p,max(6,int(i.get("fontSize",18))))
                i["fontPath"]=p; self.update_props(); self.draw()
            except Exception as e: messagebox.showerror("Font",f"Could not load this font: {e}")

    def pick_color(self,i):
        c=colorchooser.askcolor(i["color"])[1]
        if c:i["color"]=c;self.draw()

    def background(self):
        c=colorchooser.askcolor(self.bg)[1]
        if c:self.bg=c;self.draw()

    def font(self,size,bold=False,font_path=""):
        paths=([font_path] if font_path and Path(font_path).exists() else []) + ["C:/Windows/Fonts/arialbd.ttf" if bold else "C:/Windows/Fonts/arial.ttf",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
        for p in paths:
            if Path(p).exists():
                try:return ImageFont.truetype(p,max(6,int(size)))
                except:pass
        return ImageFont.load_default()

    def paste_clip(self,target,layer,x,y):
        x,y=int(x),int(y); l,t=max(0,x),max(0,y); r,b=min(W,x+layer.width),min(H,y+layer.height)
        if r>l and b>t:target.alpha_composite(layer.crop((l-x,t-y,r-x,b-y)),(l,t))

    def draw(self):
        c=self.canvas; c.delete("all")
        art=Image.new("RGBA",(W,H),self.bg)

        def draw_dynamic(draw, i):
            x,y=int(i["x"]),int(i["y"])
            w,h=max(1,int(i["w"])),max(8,int(i["h"]))
            fs=min(int(i["fontSize"]),max(8,h-4))
            font=self.font(fs,i.get("bold",False),i.get("fontPath", ""))
            color=i.get("color","#ffffff")
            # PIL preview uses the same font renderer and pixel size as the FACE compiler.
            def centered_text(text, bx, by, bw, bh, fnt):
                box=draw.textbbox((0,0),text,font=fnt)
                tw,th=box[2]-box[0],box[3]-box[1]
                draw.text((bx+(bw-tw)//2-box[0],by+(bh-th)//2-box[1]),text,font=fnt,fill=color)
            if i["type"]=="time":
                gw=max(5,w//5); centered_text("12",x,y,gw*2,h,font)
                draw.text((x+2*gw,y),":",font=font,fill=color)
                centered_text("34",x+2*gw+max(2,gw//3),y,gw*2,h,font)
            elif i["type"]=="timeSec":
                gw=max(5,w//8); sep=max(2,gw//3)
                centered_text("12",x,y,gw*2,h,font)
                draw.text((x+2*gw,y),":",font=font,fill=color)
                centered_text("34",x+2*gw+sep,y,gw*2,h,font)
                draw.text((x+4*gw+sep,y),":",font=font,fill=color)
                centered_text("56",x+4*gw+2*sep,y,gw*2,h,font)
            elif i["type"]=="date":
                sep=max(2,w//30); gw=max(4,(w-2*sep)//8)
                centered_text("28",x,y,gw*2,h,font)
                draw.text((x+2*gw,y),".",font=font,fill=color)
                centered_text("12",x+2*gw+sep,y,gw*2,h,font)
                draw.text((x+4*gw+sep,y),".",font=font,fill=color)
                centered_text("2026",x+4*gw+2*sep,y,gw*4,h,font)
            elif i["type"]=="battery":
                iw=max(7,h//2); ih=max(6,h//3); bx=x; by=y+(h-ih)//2
                draw.rectangle((bx,by,bx+iw,by+ih),outline=color,width=1)
                draw.rectangle((bx+iw,by+ih//3,bx+iw+2,by+2*ih//3),fill=color)
                gw=max(5,(w-iw-10)//3)
                centered_text("85",x+iw+3,y,gw*3,h,font)
                draw.text((x+iw+3+3*gw+1,y),"%",font=font,fill=color)
            elif i["type"]=="steps":
                gw=max(5,w//6)
                centered_text("5420",x,y,gw*6,h,font)

        d=ImageDraw.Draw(art)
        for i in self.items:
            if i["type"]=="image" and i.get("src") and Path(i["src"]).exists():
                try:
                    with Image.open(i["src"]) as im:
                        layer=im.convert("RGBA").resize((max(1,int(i["w"])),max(1,int(i["h"]))))
                    self.paste_clip(art,layer,i["x"],i["y"])
                except: pass
            elif i["type"] in ("date","time","timeSec","battery","steps"):
                draw_dynamic(d,i)
            else:
                font=self.font(i["fontSize"],i["bold"],i.get("fontPath", ""))
                bbox=font.getbbox(i["text"] or " "); tw=max(1,bbox[2]-bbox[0]); th=max(1,bbox[3]-bbox[1])
                layer=Image.new("RGBA",(tw+8,th+8),(0,0,0,0))
                ImageDraw.Draw(layer).text((4-bbox[0],4-bbox[1]),i["text"],font=font,fill=i["color"])
                if i.get("rotation"): layer=layer.rotate(-i["rotation"],expand=True,resample=Image.Resampling.BICUBIC)
                self.paste_clip(art,layer,i["x"],i["y"])

        mask=Image.new("L",(W,H),0)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,W-1,H-1),radius=92,fill=255)
        art.putalpha(Image.composite(art.getchannel("A"),Image.new("L",(W,H),0),mask))
        self.photo=ImageTk.PhotoImage(art.resize((int(W*self.scale),int(H*self.scale))))
        c.create_image(0,0,anchor="nw",image=self.photo)
        for i in self.items:
            if self.selected and i["id"]==self.selected["id"]:
                x,y,w,h=[i[k]*self.scale for k in ("x","y","w","h")]
                c.create_rectangle(x,y,x+w,y+h,outline="#67aaff",dash=(4,2),width=2)
                c.create_rectangle(x+w-6,y+h-6,x+w+6,y+h+6,fill="#67aaff")
        self.update_layers()

    def down(self,e):
        x,y=e.x/self.scale,e.y/self.scale
        for i in reversed(self.items):
            if i["x"]<=x<=i["x"]+i["w"] and i["y"]<=y<=i["y"]+i["h"]:
                self.select(i["id"]);self.drag={"id":i["id"],"x":x,"y":y,"ix":i["x"],"iy":i["y"],"w":i["w"],"h":i["h"],"resize":x>=i["x"]+i["w"]-9 and y>=i["y"]+i["h"]-9};return
        self.select(None)

    def move(self,e):
        if not self.drag:return
        i=next((x for x in self.items if x["id"]==self.drag["id"]),None)
        if not i:return
        x,y=e.x/self.scale,e.y/self.scale;dx,dy=x-self.drag["x"],y-self.drag["y"]
        if self.drag["resize"]:i["w"]=max(8,self.drag["w"]+dx);i["h"]=max(8,self.drag["h"]+dy)
        else:i["x"]=self.drag["ix"]+dx;i["y"]=self.drag["iy"]+dy
        self.draw()

    def up(self,e):
        self.drag=None
        if self.selected:self.update_props()

    def duplicate(self):
        if self.selected:
            i={k:v for k,v in self.selected.items() if not k.startswith("_")}
            i["id"]=self.next_id;self.next_id+=1;i["x"]+=10;i["y"]+=10;self.items.append(i);self.select(i["id"])

    def delete(self):
        if self.selected:self.items=[x for x in self.items if x["id"]!=self.selected["id"]];self.select(None)

    def clear(self):
        if messagebox.askyesno("Clear all","Remove all elements?"):self.items=[];self.select(None)

    def ensure_packer(self):
        folder=APP/"compiler";folder.mkdir(exist_ok=True)
        for name in ("pack_face.py","face_codec.py"):
            p=folder/name
            if not p.exists() or p.stat().st_size<100:
                url=f"https://raw.githubusercontent.com/brigealong/miband9-face-packer/main/{name}"
                self.status.set(f"Downloading compiler: {name}");self.root.update_idletasks()
                urllib.request.urlretrieve(url,p)
        return folder

    def render_face(self,folder,project_name="00_main.fprj",prefix="main"):
        images=folder/"images";images.mkdir(parents=True,exist_ok=True)
        art=Image.new("RGBA",(W,H),self.bg)
        dynamic=[]
        for i in self.items:
            if i["type"] in ("date","time","timeSec","battery","steps"):
                dynamic.append(i);continue
            if i["type"]=="image" and i.get("src") and Path(i["src"]).exists():
                with Image.open(i["src"]) as im:
                    layer=im.convert("RGBA").resize((max(1,int(i["w"])),max(1,int(i["h"]))))
                self.paste_clip(art,layer,i["x"],i["y"])
            else:
                font=self.font(i["fontSize"],i["bold"],i.get("fontPath", ""))
                value=i.get("text", ""); bbox=font.getbbox(value or " "); tw=max(1,bbox[2]-bbox[0]); th=max(1,bbox[3]-bbox[1])
                layer=Image.new("RGBA",(tw+8,th+8),(0,0,0,0))
                ImageDraw.Draw(layer).text((4-bbox[0],4-bbox[1]),value,font=font,fill=i["color"])
                if i.get("rotation"):layer=layer.rotate(-i["rotation"],expand=True,resample=Image.Resampling.BICUBIC)
                self.paste_clip(art,layer,i["x"],i["y"])
        mask=Image.new("L",(W,H),0)
        ImageDraw.Draw(mask).rounded_rectangle((0,0,W-1,H-1),radius=92,fill=255)

        def glyphs(stem,gw,gh,color,fontsize,bold,font_path=""):
            names=[]
            font=self.font(fontsize,bold,font_path)
            for n in range(10):
                name=f"{prefix}_{stem}_{n}.png"
                im=Image.new("RGBA",(gw,gh),(0,0,0,0));d=ImageDraw.Draw(im)
                box=d.textbbox((0,0),str(n),font=font);tw,th=box[2]-box[0],box[3]-box[1]
                d.text(((gw-tw)//2-box[0],(gh-th)//2-box[1]),str(n),font=font,fill=color)
                im.save(images/name);names.append(name)
            name=f"{prefix}_{stem}_minus.png"
            im=Image.new("RGBA",(gw,gh),(0,0,0,0))
            ImageDraw.Draw(im).line((gw//5,gh//2,gw-gw//5,gh//2),fill=color,width=max(1,gh//12))
            im.save(images/name);names.append(name)
            return names

        def number(screen,name,source,x,y,digits,gw,gh,color,fontsize,bold=False,blanking=1,font_path=""):
            names=glyphs(name,gw,gh,color,fontsize,bold,font_path)
            ET.SubElement(screen,"Widget",Shape="32",Name=f"{prefix}_{name}",X=str(int(x)),Y=str(int(y)),
                Width=str(gw*digits),Height=str(gh),Alpha="255",Visible_Src="0",
                BitmapList="|".join(names),Value_Src=source,Digits=str(digits),
                Alignment="0",Blanking=str(blanking),Spacing="0")

        screen_title="Always On Display" if prefix.startswith("aod") else "Mi Band 9 Face"
        preview_name=f"{prefix}_preview.png"
        background_name=f"{prefix}_background.png"
        screen=ET.Element("Screen",Title=screen_title,Bitmap=preview_name)
        ET.SubElement(screen,"Widget",Shape="30",Name=f"{prefix}_background",Bitmap=background_name,
                      X="0",Y="0",Width="192",Height="490",Alpha="255",Visible_Src="0")
        d=ImageDraw.Draw(art)
        for idx,i in enumerate(dynamic):
            x,y=int(i["x"]),int(i["y"]);w=max(1,int(i["w"]));h=max(8,int(i["h"]))
            color=i["color"];fs=min(int(i["fontSize"]),max(8,h-4));bold=i["bold"]
            if i["type"]=="time":
                gw=max(5,w//5);number(screen,f"hour_{idx}","0811",x,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
                d.text((x+2*gw,y),":",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
                number(screen,f"minute_{idx}","1011",x+2*gw+max(2,gw//3),y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
            elif i["type"]=="timeSec":
                gw=max(5,w//8);sep=max(2,gw//3)
                number(screen,f"hour_{idx}","0811",x,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
                d.text((x+2*gw,y),":",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
                number(screen,f"minute_{idx}","1011",x+2*gw+sep,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
                d.text((x+4*gw+sep,y),":",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
                number(screen,f"second_{idx}","1811",x+4*gw+2*sep,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
            elif i["type"]=="date":
                sep=max(2,w//30);gw=max(4,(w-2*sep)//8)
                number(screen,f"day_{idx}","1812",x,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
                d.text((x+2*gw,y),".",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
                number(screen,f"month_{idx}","1012",x+2*gw+sep,y,2,gw,h,color,fs,bold,0,i.get("fontPath", ""))
                d.text((x+4*gw+sep,y),".",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
                number(screen,f"year_{idx}","0812",x+4*gw+2*sep,y,4,gw,h,color,fs,bold,0,i.get("fontPath", ""))
            elif i["type"]=="battery":
                iw=max(7,h//2);ih=max(6,h//3);bx=x;by=y+(h-ih)//2
                d.rectangle((bx,by,bx+iw,by+ih),outline=color,width=1)
                d.rectangle((bx+iw,by+ih//3,bx+iw+2,by+2*ih//3),fill=color)
                gw=max(5,(w-iw-10)//3)
                number(screen,f"battery_{idx}","0841",x+iw+3,y,3,gw,h,color,fs,bold,1,i.get("fontPath", ""))
                d.text((x+iw+3+3*gw+1,y),"%",font=self.font(fs,bold,i.get("fontPath", "")),fill=color)
            elif i["type"]=="steps":
                gw=max(5,w//6)
                number(screen,f"steps_{idx}","0821",x,y,6,gw,h,color,fs,bold,1,i.get("fontPath", ""))

        art.putalpha(Image.composite(art.getchannel("A"),Image.new("L",(W,H),0),mask))
        art.save(images/background_name);art.save(images/preview_name)
        root=ET.Element("FaceProject",DeviceType="366",Id="167210065")
        root.append(screen)
        ET.indent(root)
        ET.ElementTree(root).write(folder/project_name,encoding="utf-8",xml_declaration=True)

    def export(self):
        self.store_current_motif()
        if not any(m["items"] for m in self.motifs):
            messagebox.showwarning("Empty project","Add elements to at least one style.")
            return
        if self.aod["enabled"] and not self.aod["items"]:
            messagebox.showwarning("AOD","AOD is enabled but contains no elements. Add an item such as a clock, or disable AOD.")
            return
        out=filedialog.asksaveasfilename(defaultextension=".face",filetypes=[("Mi Band 9 FACE","*.face")])
        if not out:return
        try:
            compiler=self.ensure_packer()
            with tempfile.TemporaryDirectory(prefix="band9_face_") as tmp:
                project=Path(tmp)/"project"
                project.mkdir()
                original_bg,original_items=self.bg,self.items
                original_editing=self.editing_aod
                try:
                    for idx,m in enumerate(self.motifs):
                        self.bg=m["background"]
                        self.items=[dict(x) for x in m["items"]]
                        fname="00_main.fprj" if idx==0 else f"{idx:02d}_motif_{idx+1}.fprj"
                        self.render_face(project,project_name=fname,prefix=f"motif{idx}")
                    if self.aod["enabled"]:
                        aod_dir=project/"AOD"
                        aod_dir.mkdir()
                        self.bg=self.aod["background"]
                        self.items=[dict(x) for x in self.aod["items"]]
                        self.render_face(aod_dir,project_name="AOD.fprj",prefix="aod")
                    face_path=Path(tmp)/"combined.face"
                    cmd=[sys.executable,str(compiler/"pack_face.py"),str(project),str(face_path),
                         "--id",str(int(time.time())%900000000+100000000)]
                    self.status.set("Building one .face file with styles"+(" and AOD…" if self.aod["enabled"] else "…"))
                    self.root.update_idletasks()
                    result=subprocess.run(cmd,cwd=compiler,capture_output=True,text=True)
                    if result.returncode:
                        raise RuntimeError((result.stdout+"\n"+result.stderr).strip())
                    data=face_path.read_bytes()
                    if data[:4]!=bytes.fromhex("5aa53412"):
                        raise ValueError("Invalid FACE file header.")
                    expected_faces=len(self.motifs)+(1 if self.aod["enabled"] else 0)
                    if len(data)<=40 or data[28]!=expected_faces:
                        raise ValueError(f"The file contains {data[28] if len(data)>28 else 'none'} records; expected {expected_faces}.")
                    shutil.copy2(face_path,out)
                finally:
                    self.editing_aod=original_editing
                    if original_editing:
                        self.bg=self.aod["background"];self.items=[dict(x) for x in self.aod["items"]]
                    else:
                        m=self.motifs[self.motif_index]
                        self.bg=m["background"];self.items=[dict(x) for x in m["items"]]
            self.status.set("Single .face file saved: "+out)
            details=f"Styles: {len(self.motifs)}\nAOD: {'included' if self.aod['enabled'] else 'disabled'}"
            messagebox.showinfo("Done",f"Created ONE .face file!\n{details}\n\nAll styles and AOD are included in the same file.")
        except Exception as e:
            self.status.set("Export error")
            messagebox.showerror("Export",f"{e}\n\nAn internet connection is required on the first export to download the compiler.")


def main():
    root=tk.Tk();Creator(root);root.mainloop()
if __name__=="__main__":main()
