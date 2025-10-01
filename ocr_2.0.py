#ใช้งานไฟล์นี้อยู่เวอร์ชันปรับปรุง
# ตอนแรกไฟล์ทำงานแบบ Sequential Processing (การประมวลผลแบบลำดับ)
#แต่ตอนนี้ปรับปรุงให้ทำงานแบบ Parallel Processing (การประมวลผลแบบขนาน)
import os
import sys
from pathlib import Path
from typhoon_ocr import ocr_document
from PyPDF2 import PdfReader
import time
from concurrent.futures import ThreadPoolExecutor, as_completed, TimeoutError
import threading

# ตั้งค่า OpenAI API Key
os.environ["OPENAI_API_KEY"] = "sk-VdbTQH0jII0bIEaF1VgaXsnIqKqaynJP1KnPVhEae6h8m96J"

# ตั้งค่า encoding
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

# Global สำหรับสถิติ real-time
class ProgressTracker:
    def __init__(self):
        self.lock = threading.Lock()
        self.total_files = 0
        self.processed_files = 0
        self.error_files = 0
        self.skipped_files = 0
        self.current_processing = []
        self.start_time = time.time()
    
    def update_progress(self, processed=0, error=0, skipped=0):
        with self.lock:
            self.processed_files += processed
            self.error_files += error
            self.skipped_files += skipped
            self.show_progress()
    
    def add_processing(self, filename):
        with self.lock:
            self.current_processing.append(filename)
    
    def remove_processing(self, filename):
        with self.lock:
            if filename in self.current_processing:
                self.current_processing.remove(filename)
    
    def show_progress(self):
        elapsed = time.time() - self.start_time
        completed = self.processed_files + self.error_files + self.skipped_files
        remaining = self.total_files - completed
        
        if completed > 0:
            avg_time = elapsed / completed
            eta_seconds = remaining * avg_time
            eta_hours = eta_seconds / 3600
        else:
            eta_hours = 0
        
        print(f"\r📊 Progress: {completed}/{self.total_files} "
              f"(✅{self.processed_files} ❌{self.error_files} ⏭️{self.skipped_files}) "
              f"ETA: {eta_hours:.1f}h", end="", flush=True)

progress = ProgressTracker()

def process_single_file_optimized(file_path, source_folder, output_folder, force_reprocess=False):
    """ประมวลผลไฟล์เดียว - เวอร์ชันปรับปรุง"""
    file = os.path.basename(file_path)
    
    # สร้างเส้นทางสำหรับไฟล์ output
    relative_path = os.path.relpath(file_path, source_folder)
    relative_dir = os.path.dirname(relative_path)
    file_name = Path(file).stem
    
    if relative_dir:
        output_dir = os.path.join(output_folder, relative_dir)
    else:
        output_dir = output_folder
    os.makedirs(output_dir, exist_ok=True)
    
    output_file = os.path.join(output_dir, f"{file_name}.txt")
    
    # ตรวจสอบว่าไฟล์ถูก OCR แล้วหรือยัง (เว้นแต่ force_reprocess จะเป็น True)
    if os.path.exists(output_file) and not force_reprocess:
        return "skipped"
    
    progress.add_processing(file)
    
    try:
        # OCR ไฟล์ด้วยวิธีปรับปรุงแล้ว
        if file.lower().endswith('.pdf'):
            full_text = ocr_pdf_file_optimized(file_path)
        else:
            full_text = ocr_document(
                pdf_or_image_path=file_path,
                task_type='structure'
            )
        
        # บันทึกผลลัพธ์
        with open(output_file, 'w', encoding='utf-8') as f:
            f.write(f"ไฟล์: {file}\n")
            f.write(f"เส้นทางเต็ม: {file_path}\n")
            f.write(f"โฟลเดอร์ต้นทาง: {os.path.dirname(file_path)}\n")
            f.write(f"เส้นทางสัมพันธ์: {relative_path}\n")
            f.write("=" * 50 + "\n\n")
            f.write(full_text)
        
        progress.remove_processing(file)
        return "processed"
        
    except Exception as e:
        progress.remove_processing(file)
        
        # บันทึกไฟล์ error
        error_file = os.path.join(output_dir, f"{file_name}_ERROR.txt")
        with open(error_file, 'w', encoding='utf-8') as f:
            f.write(f"ไฟล์: {file}\n")
            f.write(f"เส้นทางเต็ม: {file_path}\n")
            f.write(f"เส้นทางสัมพันธ์: {relative_path}\n")
            f.write(f"ข้อผิดพลาด: {str(e)}\n")
            f.write("=" * 50 + "\n")
            f.write("ไม่สามารถ OCR ไฟล์นี้ได้")
        
        return "error"

def ocr_pdf_file_optimized(pdf_path):
    """OCR ไฟล์ PDF แบบปรับปรุงแล้ว - ไม่ใช้ signal timeout"""
    try:
        reader = PdfReader(pdf_path)
        num_pages = len(reader.pages)
        
        # สำหรับ PDF ขนาดใหญ่ ลองทำทั้งไฟล์ก่อน
        if num_pages > 10:
            try:
                # ลอง OCR ทั้งไฟล์ในครั้งเดียว (เร็วกว่า)
                full_text = ocr_document(
                    pdf_or_image_path=pdf_path,
                    task_type='structure'
                )
                return f"PDF {num_pages} หน้า - OCR ทั้งไฟล์\n\n{full_text}"
                
            except Exception as e:
                # ถ้าทั้งไฟล์ไม่ได้ ค่อยทำทีละหน้า (แต่จำกัดหน้า)
                return ocr_pdf_page_by_page_limited(pdf_path, num_pages)
        else:
            # PDF เล็ก ทำทีละหน้าปกติ
            return ocr_pdf_page_by_page_limited(pdf_path, num_pages)
        
    except Exception as e:
        return f"ไม่สามารถเปิดไฟล์ PDF ได้: {str(e)}"

def ocr_pdf_page_by_page_limited(pdf_path, num_pages):
    """OCR PDF ทีละหน้า แต่จำกัดจำนวนหน้า"""
    ocr_results = []
    max_pages_to_process = min(num_pages, 50)  # จำกัดไม่เกิน 50 หน้า
    
    for page_num in range(1, max_pages_to_process + 1):
        try:
            page_text = ocr_document(
                pdf_or_image_path=pdf_path,
                task_type='structure',
                page_num=page_num
            )
            ocr_results.append(f"\n--- หน้า {page_num} ---\n{page_text}")
            
        except Exception as e:
            ocr_results.append(f"\n--- หน้า {page_num} (ข้อผิดพลาด) ---\nไม่สามารถประมวลผลได้: {str(e)}")
    
    if max_pages_to_process < num_pages:
        ocr_results.append(f"\n--- หมายเหตุ ---\nประมวลผลเฉพาะ {max_pages_to_process} หน้าแรก จากทั้งหมด {num_pages} หน้า")
    
    return "\n".join(ocr_results)

def ocr_bulk_process_parallel(source_folder="downloads_old", output_folder="ocr_output", max_workers=3, force_reprocess=False):
    """
    OCR ไฟล์ทั้งหมดในโฟลเดอร์ downloads_old แบบ parallel processing
    force_reprocess: ถ้าเป็น True จะ OCR ใหม่แม้ไฟล์ output มีอยู่แล้ว
    """
    if not os.path.exists(source_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {source_folder}")
        return
    
    print(f"🚀 เริ่มต้น OCR ทั้งโฟลเดอร์: {source_folder}")
    print(f"📁 ผลลัพธ์จะบันทึกที่: {output_folder}")
    print(f"🔧 จำนวน workers: {max_workers}")
    if force_reprocess:
        print(f"⚠️  โหมด FORCE: จะ OCR ไฟล์ใหม่ทั้งหมด (แม้มีไฟล์อยู่แล้ว)")
    print("=" * 70)
    
    # สร้างโฟลเดอร์ output
    os.makedirs(output_folder, exist_ok=True)
    
    # รวบรวมไฟล์ทั้งหมด
    all_tasks = []
    for root, dirs, files in os.walk(source_folder):
        ocr_files = [f for f in files if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg'))]
        for file in ocr_files:
            file_path = os.path.join(root, file)
            all_tasks.append((file_path, source_folder, output_folder))
    
    progress.total_files = len(all_tasks)
    print(f"📋 พบไฟล์ทั้งหมด: {progress.total_files} ไฟล์")
    
    if progress.total_files == 0:
        print("❌ ไม่พบไฟล์ที่สามารถ OCR ได้")
        return
    
    # ประมวลผลแบบ parallel
    try:
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            # Submit งานทั้งหมด
            future_to_task = {
                executor.submit(process_single_file_optimized, task[0], task[1], task[2], force_reprocess): task 
                for task in all_tasks
            }
            
            # รับผลลัพธ์
            for future in as_completed(future_to_task):
                task = future_to_task[future]
                try:
                    result = future.result()
                    if result == "processed":
                        progress.update_progress(processed=1)
                    elif result == "error":
                        progress.update_progress(error=1)
                    elif result == "skipped":
                        progress.update_progress(skipped=1)
                except Exception as e:
                    progress.update_progress(error=1)
                    print(f"\n❌ ข้อผิดพลาดไม่คาดคิด: {e}")
    
    except KeyboardInterrupt:
        print(f"\n⏹️  ผู้ใช้หยุดการทำงาน (Ctrl+C)")
        return
    
    # แสดงสถิติสุดท้าย
    print("\n" + "=" * 70)
    print(f"🎉 เสร็จสิ้น OCR ทั้งโฟลเดอร์: {source_folder}")
    print(f"📊 สถิติรวมทั้งหมด:")
    print(f"  - ไฟล์ทั้งหมด: {progress.total_files}")
    print(f"  - ประมวลผลสำเร็จ: {progress.processed_files}")
    print(f"  - ข้ามไฟล์ (มีแล้ว): {progress.skipped_files}")
    print(f"  - ข้อผิดพลาด: {progress.error_files}")
    elapsed_hours = (time.time() - progress.start_time) / 3600
    print(f"  - เวลาที่ใช้: {elapsed_hours:.1f} ชั่วโมง")
    print(f"📁 ไฟล์ผลลัพธ์อยู่ที่: {output_folder}")

def estimate_time_remaining(source_folder="downloads_old"):
    """ประมาณการเวลาที่เหลือ"""
    print("📊 กำลังประเมินเวลา...")
    
    total_files = 0
    total_pages = 0
    large_files = 0
    
    for root, dirs, files in os.walk(source_folder):
        for file in files:
            if file.lower().endswith('.pdf'):
                file_path = os.path.join(root, file)
                try:
                    reader = PdfReader(file_path)
                    pages = len(reader.pages)
                    total_pages += pages
                    total_files += 1
                    if pages > 20:
                        large_files += 1
                except:
                    total_files += 1
                    total_pages += 5  # ประมาณการ
            elif file.lower().endswith(('.png', '.jpg', '.jpeg')):
                total_files += 1
                total_pages += 1
    
    # ประมาณการเวลา (คร่าวๆ)
    avg_time_per_page = 8  # วินาที (รวม API delay)
    total_seconds = total_pages * avg_time_per_page
    
    hours = total_seconds / 3600
    
    print(f"📈 การประเมิน:")
    print(f"  - ไฟล์ทั้งหมด: {total_files}")
    print(f"  - หน้าทั้งหมดประมาณ: {total_pages}")
    print(f"  - ไฟล์ใหญ่ (>20 หน้า): {large_files}")
    print(f"  - เวลาที่คาดว่าจะใช้: {hours:.1f} ชั่วโมง")
    print(f"  - ด้วย 3 workers พร้อมกัน: {hours/3:.1f} ชั่วโมง")
    
    return hours

def check_existing_output(output_folder="ocr_output"):
    """ตรวจสอบไฟล์ output ที่มีอยู่แล้ว"""
    if not os.path.exists(output_folder):
        return 0, 0
    
    txt_files = []
    for root, dirs, files in os.walk(output_folder):
        txt_files.extend([os.path.join(root, f) for f in files if f.endswith('.txt') and not f.endswith('_ERROR.txt')])
    
    total_txt = len(txt_files)
    empty_files = 0
    
    # ตรวจสอบไฟล์ที่มีขนาดเล็กมาก (อาจจะว่างหรือไม่มีข้อมูล OCR)
    for txt_file in txt_files:
        try:
            size = os.path.getsize(txt_file)
            if size < 200:  # น้อยกว่า 200 bytes (แสดงว่าอาจจะไม่มีข้อมูล OCR จริง)
                empty_files += 1
        except:
            pass
    
    return total_txt, empty_files

def main():
    source_folder = "downloads_old"
    
    # ตรวจสอบว่ามีโฟลเดอร์ downloads_old หรือไม่
    if not os.path.exists(source_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {source_folder}")
        return
    
    # ตรวจสอบไฟล์ output ที่มีอยู่
    existing_txt, empty_files = check_existing_output("ocr_output")
    if existing_txt > 0:
        print(f"📂 พบไฟล์ output อยู่แล้ว: {existing_txt} ไฟล์")
        if empty_files > 0:
            print(f"⚠️  ไฟล์ที่อาจจะว่างหรือมีปัญหา: {empty_files} ไฟล์")
    
    # ประเมินเวลาก่อน
    estimated_hours = estimate_time_remaining(source_folder)
    
    print(f"\n❓ ต้องการเริ่มต้น OCR แบบ parallel processing หรือไม่?")
    print(f"   ⚡ จะรันด้วย 3 workers พร้อมกัน")
    print(f"   ⏱️  คาดว่าจะใช้เวลา {estimated_hours/3:.1f} ชั่วโมง")
    print("\n   ตัวเลือก:")
    print("   - กด Enter = OCR เฉพาะไฟล์ที่ยังไม่ได้ OCR")
    print("   - พิมพ์ 'force' = OCR ใหม่ทั้งหมด (ไม่สนว่ามีไฟล์อยู่แล้ว)")
    print("   - กด Ctrl+C = ยกเลิก")
    
    try:
        user_input = input("\n👉 ").strip().lower()
        force_reprocess = (user_input == 'force')
        
        if force_reprocess:
            print("\n⚠️  โหมด FORCE: จะ OCR ไฟล์ใหม่ทั้งหมด!")
            confirm = input("   ยืนยันหรือไม่? (พิมพ์ 'yes' เพื่อยืนยัน): ").strip().lower()
            if confirm != 'yes':
                print("❌ ยกเลิกการทำงาน")
                return
        
        print("\n🚀 เริ่มต้น Parallel OCR...")
        ocr_bulk_process_parallel(source_folder, "ocr_output", max_workers=3, force_reprocess=force_reprocess)
        
    except KeyboardInterrupt:
        print("\n\n⏹️  ผู้ใช้ยกเลิกการทำงาน")
        return

if __name__ == "__main__":
    main()