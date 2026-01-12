
import tkinter as tk
from tkinter import filedialog, messagebox, ttk, colorchooser
import imageio.v2 as iio
import imageio_ffmpeg
import os
import threading
import sys
import fitz  # PyMuPDF
from PIL import Image
import traceback

# --- FFmpeg Path Logic ---
def get_ffmpeg_path():
    """
    Locates the FFmpeg binary.
    In frozen state (PyInstaller), it receives it from the spec file (datas/binaries).
    We try to find it in sys._MEIPASS.
    """
    if getattr(sys, 'frozen', False):
        base_path = sys._MEIPASS
        # Walk through _MEIPASS to find the ffmpeg exe. 
        # It's usually in a subdirectory like 'imageio_ffmpeg/binaries' or just root depending on how it was packed.
        for root, dirs, files in os.walk(base_path):
            for file in files:
                if file.lower().startswith("ffmpeg") and file.lower().endswith(".exe"):
                    return os.path.join(root, file)
    
    # Fallback / Dev mode
    return imageio_ffmpeg.get_ffmpeg_exe()

# Set env immediately
os.environ["IMAGEIO_FFMPEG_EXE"] = get_ffmpeg_path()
# -------------------------

class ConverterApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Universal Image Converter")
        self.root.geometry("650x900")
        
        self.font_large = ('Microsoft JhengHei', 12)
        self.font_normal = ('Microsoft JhengHei', 10)
        self.font_small = ('Microsoft JhengHei', 8)

        self.files = []
        self.output_directory = ""

        # UI Setup
        self.setup_ui()
        
        # Data
        self.ext_video = ('.mp4', '.avi', '.mkv', '.mov', '.flv', '.wmv', '.webm', '.gif')
        self.ext_image = ('.jpg', '.jpeg', '.png', '.bmp', '.tiff', '.tif', '.webp', 
                          '.3fr', '.arw', '.avif', '.crw', '.dng', '.cr2', '.dcr', '.erf', '.cr3', '.dds', 
                          '.fff', '.jfif', '.nef', '.raw', '.heic', '.orf', '.psd', '.x3f', '.heif', '.mrw', '.pef', '.raf')
        self.ext_pymupdf = ('.pdf', '.ai', '.svg')
        self.supported_exts = self.ext_video + self.ext_image + self.ext_pymupdf
        
        self.update_bg_ui()
        self.on_format_change(None)

    def setup_ui(self):
        # FRAME: Input
        input_frame = tk.LabelFrame(self.root, text="匯入 (Import)", font=self.font_normal, padx=10, pady=5)
        input_frame.pack(fill=tk.X, padx=10, pady=5)
        
        tk.Button(input_frame, text="匯入檔案 (Import Files)", font=self.font_normal, command=self.import_files, bg="#e0e0e0").pack(side=tk.LEFT, padx=5)
        tk.Button(input_frame, text="匯入資料夾 (Import Folder)", font=self.font_normal, command=self.import_folder, bg="#e0e0e0").pack(side=tk.LEFT, padx=5)
        self.btn_clear = tk.Button(input_frame, text="清除列表 (Clear)", font=self.font_normal, command=self.clear_list, bg="#ffdddd")
        self.btn_clear.pack(side=tk.RIGHT, padx=5)

        # FRAME: Options
        options_frame = tk.LabelFrame(self.root, text="設定 (Options)", font=self.font_normal, padx=10, pady=5)
        options_frame.pack(fill=tk.X, padx=10, pady=5)

        # Export All
        self.var_export_all = tk.BooleanVar(value=True)
        self.chk_export_all = tk.Checkbutton(options_frame, text="匯出所有影格/頁面 (Export All Frames/Pages)", variable=self.var_export_all, font=self.font_normal)
        self.chk_export_all.pack(anchor=tk.W, padx=5, pady=2)

        # Format
        fmt_frame = tk.Frame(options_frame)
        fmt_frame.pack(fill=tk.X, padx=5, pady=2)
        tk.Label(fmt_frame, text="匯出格式 (Output Format):", font=self.font_normal).pack(side=tk.LEFT)
        self.combo_format = ttk.Combobox(fmt_frame, values=["PNG", "JPG", "GIF", "BMP", "TIFF", "WEBP"], state="readonly", width=10, font=self.font_normal)
        self.combo_format.set("PNG")
        self.combo_format.pack(side=tk.LEFT, padx=5)
        self.combo_format.bind("<<ComboboxSelected>>", self.on_format_change)

        # Scale
        scale_frame = tk.Frame(options_frame)
        scale_frame.pack(fill=tk.X, padx=5, pady=2)
        tk.Label(scale_frame, text="縮放 (Scale %):", font=self.font_normal).pack(side=tk.LEFT)
        self.var_scale = tk.IntVar(value=100)
        tk.Scale(scale_frame, from_=10, to=100, orient=tk.HORIZONTAL, variable=self.var_scale, font=self.font_small, length=200).pack(side=tk.LEFT, padx=5)

        # Background
        bg_frame = tk.Frame(options_frame)
        bg_frame.pack(fill=tk.X, padx=5, pady=2)
        tk.Label(bg_frame, text="背景 (Background):", font=self.font_normal).pack(side=tk.LEFT)
        self.var_bg_type = tk.StringVar(value="transparent")
        self.rb_transparent = tk.Radiobutton(bg_frame, text="透明 (Transparent)", variable=self.var_bg_type, value="transparent", command=self.update_bg_ui, font=self.font_normal)
        self.rb_transparent.pack(side=tk.LEFT)
        self.rb_solid = tk.Radiobutton(bg_frame, text="自訂顏色 (Color)", variable=self.var_bg_type, value="solid", command=self.update_bg_ui, font=self.font_normal)
        self.rb_solid.pack(side=tk.LEFT)
        self.bg_color = "#FFFFFF" 
        self.btn_pick_color = tk.Button(bg_frame, text="選擇顏色 (Pick)", command=self.pick_color, font=self.font_small, bg=self.bg_color, width=10)
        self.btn_pick_color.pack(side=tk.LEFT, padx=5)

        # FRAME: Advanced
        adv_frame = tk.LabelFrame(self.root, text="進階 (Video/GIF)", font=self.font_normal, padx=10, pady=5)
        adv_frame.pack(fill=tk.X, padx=10, pady=5)

        # Trimming
        trim_frame = tk.Frame(adv_frame)
        trim_frame.pack(fill=tk.X, padx=5, pady=2)
        tk.Label(trim_frame, text="剪輯範圍 (秒) (Trim Sec):", font=self.font_normal).pack(side=tk.LEFT)
        tk.Label(trim_frame, text="Start:", font=self.font_small).pack(side=tk.LEFT, padx=2)
        self.entry_start = tk.Entry(trim_frame, width=5)
        self.entry_start.insert(0, "0")
        self.entry_start.pack(side=tk.LEFT, padx=2)
        tk.Label(trim_frame, text="End:", font=self.font_small).pack(side=tk.LEFT, padx=2)
        self.entry_end = tk.Entry(trim_frame, width=5)
        self.entry_end.pack(side=tk.LEFT, padx=2)

        # GIF Settings
        self.gif_settings_frame = tk.Frame(adv_frame)
        tk.Label(self.gif_settings_frame, text="GIF 設定 (Settings):", font=self.font_normal).pack(side=tk.LEFT)
        tk.Label(self.gif_settings_frame, text="FPS:", font=self.font_small).pack(side=tk.LEFT, padx=2)
        self.var_fps = tk.IntVar(value=10)
        tk.Entry(self.gif_settings_frame, textvariable=self.var_fps, width=5).pack(side=tk.LEFT, padx=2)
        self.var_loop = tk.BooleanVar(value=True)
        tk.Checkbutton(self.gif_settings_frame, text="循環播放 (Loop)", variable=self.var_loop, font=self.font_small).pack(side=tk.LEFT, padx=10)

        # Output Path
        output_frame = tk.LabelFrame(self.root, text="匯出 (Export)", font=self.font_normal, padx=10, pady=5)
        output_frame.pack(fill=tk.X, padx=10, pady=5)
        self.lbl_output_path = tk.Label(output_frame, text="預設路徑 (Default)", font=self.font_small, fg="gray", wraplength=450, justify=tk.LEFT)
        self.lbl_output_path.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=5)
        tk.Button(output_frame, text="選擇資料夾 (Select Output)", font=self.font_normal, command=self.select_output_folder).pack(side=tk.RIGHT, padx=5)

        # Listbox
        list_frame = tk.Frame(self.root, padx=10, pady=5)
        list_frame.pack(fill=tk.BOTH, expand=True)
        self.listbox = tk.Listbox(list_frame, selectmode=tk.EXTENDED, font=self.font_normal)
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scrollbar = tk.Scrollbar(list_frame, orient="vertical", command=self.listbox.yview)
        scrollbar.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.config(yscrollcommand=scrollbar.set)
        
        # Convert Button & Status
        self.btn_convert = tk.Button(self.root, text="開始轉換 (Start Conversion)", font=self.font_large, command=self.start_conversion_thread, bg="#4CAF50", fg="white")
        self.btn_convert.pack(pady=10, ipadx=20)
        self.lbl_status = tk.Label(self.root, text="就緒 (Ready)", font=self.font_normal, fg="blue")
        self.lbl_status.pack(pady=5)
        self.progress = ttk.Progressbar(self.root, orient=tk.HORIZONTAL, length=500, mode='determinate')
        self.progress.pack(pady=5)
        tk.Label(self.root, text="Copyright © Liyuchiutiger Gongminshen", font=self.font_small, fg="gray").pack(side=tk.BOTTOM, pady=5)

    # --- UI Events ---
    def update_bg_ui(self):
        if self.var_bg_type.get() == "solid":
            self.btn_pick_color.config(state=tk.NORMAL)
        else:
            self.btn_pick_color.config(state=tk.DISABLED)

    def on_format_change(self, event):
        fmt = self.combo_format.get()
        if fmt in ["JPG", "BMP"]:
            self.var_bg_type.set("solid")
            self.rb_transparent.config(state=tk.DISABLED)
            self.update_bg_ui()
        else:
            self.rb_transparent.config(state=tk.NORMAL)
        
        if fmt == "GIF":
            self.gif_settings_frame.pack(fill=tk.X, padx=5, pady=2)
        else:
            self.gif_settings_frame.pack_forget()

    def pick_color(self):
        color = colorchooser.askcolor(title="Background Color", color=self.bg_color)
        if color[1]:
            self.bg_color = color[1]
            self.btn_pick_color.config(bg=self.bg_color)

    def select_output_folder(self):
        folder = filedialog.askdirectory()
        if folder: self.set_output_path(folder)

    def set_output_path(self, path):
        self.output_directory = path
        self.lbl_output_path.config(text=f"Export to: {self.output_directory}")

    def import_files(self):
        filenames = filedialog.askopenfilenames(title='Select Files', filetypes=(('Supported', '*' + ' *'.join(self.supported_exts)), ('All', '*.*')))
        if filenames:
            self.add_files(filenames)
            if not self.output_directory and self.files:
                 self.set_output_path(os.path.join(os.path.dirname(self.files[0]), "output"))

    def import_folder(self):
        folder = filedialog.askdirectory(title="Select Folder")
        if folder:
            found = []
            for root, dirs, files in os.walk(folder):
                for file in files:
                    if file.lower().endswith(self.supported_exts):
                        found.append(os.path.join(root, file))
                break
            if found:
                self.add_files(found)
                self.set_output_path(os.path.join(folder, "output"))
            else:
                messagebox.showinfo("Info", "No supported files found.")

    def add_files(self, filenames):
        count = 0
        for f in filenames:
            if f not in self.files:
                self.files.append(f)
                self.listbox.insert(tk.END, f)
                count += 1
        self.lbl_status.config(text=f"Added {count}, Total: {len(self.files)}")

    def clear_list(self):
        self.files = []
        self.listbox.delete(0, tk.END)
        self.lbl_status.config(text="Cleared")

    def toggle_ui(self, state):
        s = tk.NORMAL if state else tk.DISABLED
        for w in [self.btn_convert, self.btn_clear]: w.config(state=s)
        self.combo_format.config(state="readonly" if state else tk.DISABLED)

    # --- Logic ---
    def start_conversion_thread(self):
        if not self.files or not self.output_directory:
            messagebox.showwarning("Warning", "Please import files and set output directory.")
            return
        self.toggle_ui(False)
        threading.Thread(target=self.convert_files_safe).start()

    def convert_files_safe(self):
        try:
            self.convert_files()
        except Exception:
            err = traceback.format_exc()
            self.root.after(0, lambda: messagebox.showerror("Detailed/Critical Error", err))
            self.root.after(0, self.toggle_ui, True)

    def convert_files(self):
        target_format = self.combo_format.get().lower() 
        pil_format = "JPEG" if target_format == "jpg" else target_format.upper()
        bg_type = self.var_bg_type.get()
        bg_color = self.bg_color
        total = len(self.files)
        
        if not os.path.exists(self.output_directory):
            try:
                os.makedirs(self.output_directory)
            except Exception as e:
                raise Exception(f"Cannot create dir: {e}")

        success_count = 0
        errors = []
        
        # Debug Info
        ffmpeg_path = os.environ.get("IMAGEIO_FFMPEG_EXE", "Not Set")

        for i, input_file in enumerate(self.files):
            try:
                filename = os.path.basename(input_file)
                self.root.after(0, self.update_status, f"Converting ({i+1}/{total}): {filename}", i, total)
                
                name_no_ext = os.path.splitext(filename)[0]
                ext = os.path.splitext(filename)[1].lower()
                
                frames_to_save = [] 

                if ext in self.ext_pymupdf:
                    frames_to_save = self.process_pymupdf(input_file, bg_type, bg_color)
                elif ext in self.ext_video:
                    frames_to_save = self.process_video(input_file, bg_type, bg_color)
                else: 
                     frames_to_save = self.process_image_pil(input_file, bg_type, bg_color)
                
                if frames_to_save:
                    self.save_frames_result(frames_to_save, name_no_ext, target_format, pil_format)
                    success_count += 1
                    
            except Exception as e:
                err_msg = f"File: {filename}\nError: {str(e)}\nFFmpeg: {ffmpeg_path}\n{traceback.format_exc()}"
                print(err_msg)
                errors.append(err_msg)

        self.root.after(0, self.conversion_complete, success_count, total, errors)

    def process_image_utils(self, img, bg_type, bg_color):
        scale = self.var_scale.get()
        if scale < 100:
            new_w = int(img.width * scale / 100)
            new_h = int(img.height * scale / 100)
            img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

        if img.mode == 'P': img = img.convert('RGBA')
        if bg_type == "solid":
            background = Image.new('RGBA', img.size, bg_color)
            if img.mode in ('RGBA', 'LA') or (img.mode == 'P' and 'transparency' in img.info):
                if img.mode != 'RGBA': img = img.convert('RGBA')
                background.paste(img, mask=img)
                return background.convert('RGB')
            else:
                return img.convert('RGB')
        else:
             if img.mode != 'RGBA': return img.convert('RGBA')
             return img

    # --- Processors return List[Image] ---

    def process_pymupdf(self, input_file, bg_type, bg_color):
        doc = fitz.open(input_file)
        zoom = 2 
        mat = fitz.Matrix(zoom, zoom)
        pages_to_process = range(len(doc)) if self.var_export_all.get() else [0]
        results = []
        for page_num in pages_to_process:
            page = doc.load_page(page_num)
            pix = page.get_pixmap(matrix=mat, alpha=True)
            img = Image.frombytes("RGBA", [pix.width, pix.height], pix.samples)
            img = self.process_image_utils(img, bg_type, bg_color)
            results.append(img)
        return results

    def process_video(self, input_file, bg_type, bg_color):
        # Time trim
        start_t = 0.0
        end_t = None
        try:
            start_t = float(self.entry_start.get())
        except: pass
        try:
            if self.entry_end.get(): end_t = float(self.entry_end.get())
        except: pass

        reader = iio.get_reader(input_file)
        # Try metadata
        fps = 30
        try:
            meta = reader.get_meta_data()
            fps = meta.get('fps', 30)
        except: pass

        start_frame = int(start_t * fps)
        end_frame = int(end_t * fps) if end_t else None

        results = []
        
        for index, frame in enumerate(reader):
            if index < start_frame: continue
            if end_frame and index > end_frame: break
            
            # If NOT export all, stop after first valid frame
            if not self.var_export_all.get() and len(results) >= 1:
                break

            img = Image.fromarray(frame)
            img = self.process_image_utils(img, bg_type, bg_color)
            results.append(img)
            
            # Safety brake for memory if user isn't doing GIF but just sequence? 
            # Actually for GIF we really need all frames.
            # If user imports 2 hour movie, we die. 
            # Ideally generator is better, but structure here assumes list for simple GIF assembly logic.
            # Risk valid.
        
        reader.close()
        return results

    def process_image_pil(self, input_file, bg_type, bg_color):
        img = Image.open(input_file)
        results = []
        is_animated = getattr(img, "is_animated", False)
        
        if is_animated and self.var_export_all.get():
            i = 0
            while True:
                frame = img.copy()
                frame = self.process_image_utils(frame, bg_type, bg_color)
                results.append(frame)
                i += 1
                try:
                    img.seek(i)
                except EOFError:
                    break
        else:
            frame = self.process_image_utils(img, bg_type, bg_color)
            results.append(frame)
        
        return results

    # --- Saver ---
    def save_frames_result(self, frames, name_no_ext, target_ext, pil_format):
        # Check if Animated GIF requested
        is_anim_gif_target = (target_ext == "gif" and len(frames) > 1)
        
        if is_anim_gif_target:
            # Save single GIF
            out_file = os.path.join(self.output_directory, f"{name_no_ext}.gif")
            fps = self.var_fps.get()
            if fps <= 0: fps = 10
            duration = int(1000 / fps)
            loop = 0 if self.var_loop.get() else 1
            
            frames[0].save(out_file, save_all=True, append_images=frames[1:], duration=duration, loop=loop, optimize=False)
        else:
            # Save Sequence (or single)
            # If single, no numbering?
            use_numbering = len(frames) > 1 or self.var_export_all.get()
            
            for i, frame in enumerate(frames):
                if use_numbering:
                    out_name = f"{name_no_ext}_{i+1:04d}.{target_ext}"
                else:
                    out_name = f"{name_no_ext}.{target_ext}"
                
                path = os.path.join(self.output_directory, out_name)
                
                # Format specific checks
                if pil_format == "JPEG" and frame.mode == "RGBA": frame = frame.convert("RGB")
                if pil_format == "BMP" and frame.mode == "RGBA": frame = frame.convert("RGB")
                    
                frame.save(path, format=pil_format, quality=95)

    def update_status(self, msg, idx, total):
        self.lbl_status.config(text=msg)
        self.progress['value'] = (idx/total)*100

    def conversion_complete(self, success, total, errors):
        self.progress['value'] = 100
        self.lbl_status.config(text="Done")
        self.toggle_ui(True)
        
        result_msg = f"Result: {success}/{total} successful.\nLocation: {self.output_directory}"
        if errors:
            result_msg += f"\n\nErrors encountered ({len(errors)}):\n" + "\n----------------\n".join(errors[:3])
            if len(errors) > 3: result_msg += "\n...(more errors truncated)"
            messagebox.showerror("Completed with Errors", result_msg)
        else:
            messagebox.showinfo("Success", result_msg)

if __name__ == "__main__":
    try:
        root = tk.Tk()
        app = ConverterApp(root)
        root.mainloop()
    except Exception as e:
        # Last ditch global handler
        with open("fatal_error.log", "w") as f:
            f.write(traceback.format_exc())
