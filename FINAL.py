import os
import subprocess
import tempfile
from io import BytesIO
from tkinter import filedialog, messagebox

import customtkinter as ctk
import PyPDF2
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
from PIL import Image
import fitz  # PyMuPDF

# For Google Drive
from pydrive2.auth import GoogleAuth
from pydrive2.drive import GoogleDrive

# --- CONFIG ---
ctk.set_appearance_mode("System")
ctk.set_default_color_theme("blue")


# ---------------------- CONVERSION FUNCTIONS ----------------------
def doc_to_pdf(input_path, output_path):
    """Convert DOCX, PPTX, TXT, or ODT to PDF via LibreOffice or reportlab."""
    ext = os.path.splitext(input_path)[1].lower()
    if ext in ['.docx', '.pptx', '.odt', '.txt']:
        if ext == '.txt':
            # TXT → PDF via ReportLab
            with open(input_path, 'r', encoding='utf-8') as f:
                lines = f.readlines()
            c = canvas.Canvas(output_path, pagesize=letter)
            width, height = letter
            y = height - 50
            for line in lines:
                c.drawString(50, y, line.strip())
                y -= 12
                if y < 50:
                    c.showPage()
                    y = height - 50
            c.save()
        else:
            # LibreOffice conversion
            output_dir = os.path.dirname(output_path)
            base_name = os.path.basename(input_path).rsplit('.', 1)[0]
            expected_pdf = os.path.join(output_dir, f"{base_name}.pdf")
            if os.name == 'nt':
                soffice_path = r"C:\Program Files\LibreOffice\program\soffice.exe"
                cmd = [soffice_path]
            else:
                cmd = ['soffice']
            cmd.extend([
                '--headless', '--convert-to', 'pdf',
                input_path, '--outdir', output_dir
            ])
            result = subprocess.run(cmd, capture_output=True, text=True)
            if not os.path.exists(expected_pdf):
                raise Exception(f"Conversion failed for {input_path}")
            if expected_pdf != output_path:
                os.rename(expected_pdf, output_path)
    else:
        raise Exception(f"Unsupported file type: {ext}")


# ---------------------- WATERMARK ----------------------
def create_watermark(text):
    buffer = BytesIO()
    c = canvas.Canvas(buffer, pagesize=letter)
    c.setFont("Helvetica-Bold", 60)
    c.setFillColorRGB(0, 0, 0, alpha=0.15)
    page_width, page_height = letter
    for x in range(-int(page_width * 1.5), int(page_width * 1.5), 300):
        for y in range(-int(page_height * 1.5), int(page_height * 1.5), 300):
            c.drawString(x, y, text)
    c.save()
    buffer.seek(0)
    return buffer


def add_watermark(input_pdf, output_pdf, watermark_text):
    if not watermark_text:
        with open(input_pdf, 'rb') as f_in, open(output_pdf, 'wb') as f_out:
            f_out.write(f_in.read())
        return

    reader = PyPDF2.PdfReader(input_pdf)
    writer = PyPDF2.PdfWriter()

    watermark_pdf = PyPDF2.PdfReader(create_watermark(watermark_text))
    watermark_page = watermark_pdf.pages[0]

    for page in reader.pages:
        page.merge_page(watermark_page)
        writer.add_page(page)

    with open(output_pdf, 'wb') as f_out:
        writer.write(f_out)


# ---------------------- RASTERIZATION ----------------------
def rasterize_pdf(input_pdf, output_pdf):
    doc = fitz.open(input_pdf)
    images = []
    mat = fitz.Matrix(2.0, 2.0)

    for page in doc:
        pix = page.get_pixmap(matrix=mat, alpha=False)
        img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
        images.append(img)
    doc.close()

    if images:
        images[0].save(output_pdf, save_all=True, append_images=images[1:])
    else:
        raise Exception("Rasterization failed")


# ---------------------- PASSWORD PROTECTION ----------------------
def add_password(input_pdf, output_pdf, password):
    reader = PyPDF2.PdfReader(input_pdf)
    writer = PyPDF2.PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    if password:
        writer.encrypt(password)
    with open(output_pdf, 'wb') as f_out:
        writer.write(f_out)


# ---------------------- GOOGLE DRIVE ----------------------
def upload_to_drive(file_path, folder_input):
    try:
        gauth = GoogleAuth()
        gauth.LocalWebserverAuth()
        drive = GoogleDrive(gauth)

        folder_id = folder_input.strip()
        if folder_id.startswith("https://drive.google.com"):
            folder_id = folder_id.split("/")[-1].split("?")[0]

        file_drive = drive.CreateFile({
            'title': os.path.basename(file_path),
            'parents': [{'id': folder_id}] if folder_id else []
        })
        file_drive.SetContentFile(file_path)
        file_drive.Upload()
        return True, f"Uploaded to Google Drive folder ID: {folder_id or 'root'}"
    except Exception as e:
        return False, f"Upload failed: {e}"


# ---------------------- GUI ----------------------
class PDFEnhancerApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("PRO PDF Enhancer")
        self.geometry("650x500")
        self.grid_columnconfigure(0, weight=1)

        self.frame = ctk.CTkFrame(self, corner_radius=10)
        self.frame.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        self.frame.grid_columnconfigure(0, weight=1)

        ctk.CTkLabel(self.frame, text="PDF Enhancer PRO", font=ctk.CTkFont(size=24, weight="bold")).grid(row=0, column=0, pady=10)

        ctk.CTkLabel(self.frame, text="Watermark (Optional)").grid(row=1, column=0, sticky="w", padx=10)
        self.watermark_entry = ctk.CTkEntry(self.frame, placeholder_text="CONFIDENTIAL, DRAFT")
        self.watermark_entry.grid(row=2, column=0, padx=10, pady=5, sticky="ew")

        ctk.CTkLabel(self.frame, text="Password (Optional)").grid(row=3, column=0, sticky="w", padx=10)
        self.password_entry = ctk.CTkEntry(self.frame, placeholder_text="Enter password", show="*")
        self.password_entry.grid(row=4, column=0, padx=10, pady=5, sticky="ew")

        self.batch_button = ctk.CTkButton(self.frame, text="Select Files / Folder to Process", command=self.batch_select)
        self.batch_button.grid(row=5, column=0, padx=10, pady=10)

        ctk.CTkLabel(self.frame, text="Google Drive Folder ID / URL (Optional)").grid(row=6, column=0, sticky="w", padx=10)
        self.drive_entry = ctk.CTkEntry(self.frame, placeholder_text="Leave blank for root folder")
        self.drive_entry.grid(row=7, column=0, padx=10, pady=5, sticky="ew")

        self.process_button = ctk.CTkButton(self.frame, text="Start Processing", command=self.start_batch)
        self.process_button.grid(row=8, column=0, padx=10, pady=20)

        self.file_paths = []

    def batch_select(self):
        # Select multiple files or folder
        files = filedialog.askopenfilenames(
            title="Select DOCX, PPTX, TXT, ODT, PDF",
            filetypes=[("All Supported", "*.docx *.pptx *.txt *.odt *.pdf")]
        )
        folder = filedialog.askdirectory(title="Or select folder for batch processing")
        self.file_paths = list(files)
        if folder:
            for root, dirs, files in os.walk(folder):
                for f in files:
                    if f.lower().endswith(('.docx', '.pptx', '.txt', '.odt', '.pdf')):
                        self.file_paths.append(os.path.join(root, f))
        messagebox.showinfo("Batch Selected", f"{len(self.file_paths)} files selected")

    def start_batch(self):
        watermark = self.watermark_entry.get().strip()
        password = self.password_entry.get().strip()
        drive_folder = self.drive_entry.get().strip()

        for input_path in self.file_paths:
            try:
                base = os.path.basename(input_path).rsplit('.', 1)[0]
                output_path = filedialog.asksaveasfilename(
                    initialfile=f"{base}_PRO.pdf", defaultextension=".pdf",
                    filetypes=[("PDF", "*.pdf")]
                )
                if not output_path:
                    continue

                temp_pdf = tempfile.mktemp(suffix=".pdf")

                if input_path.lower().endswith('.pdf'):
                    # Skip conversion
                    os.rename(input_path, temp_pdf)
                else:
                    doc_to_pdf(input_path, temp_pdf)

                wm_pdf = tempfile.mktemp(suffix=".pdf")
                add_watermark(temp_pdf, wm_pdf, watermark)
                raster_pdf = tempfile.mktemp(suffix=".pdf")
                rasterize_pdf(wm_pdf, raster_pdf)
                add_password(raster_pdf, output_path, password)

                if drive_folder:
                    success, msg = upload_to_drive(output_path, drive_folder)
                    if success:
                        print(msg)
                    else:
                        print(msg)

            except Exception as e:
                messagebox.showerror("Error", f"Failed to process {input_path}:\n{e}")

        messagebox.showinfo("Done", "Batch processing completed!")


if __name__ == "__main__":
    app = PDFEnhancerApp()
    app.mainloop()
