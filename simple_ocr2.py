#ใช้งานไฟล์นี้อยู่ เป็นการรัน แบบเดี่ยว
import os
import sys
from pathlib import Path
from typhoon_ocr import ocr_document
from PyPDF2 import PdfReader
import signal

# ตั้งค่า OpenAI API Key
os.environ["OPENAI_API_KEY"] = "sk-VdbTQH0jII0bIEaF1VgaXsnIqKqaynJP1KnPVhEae6h8m96J"

# ตั้งค่า encoding
if sys.stdout.encoding != 'utf-8':
    sys.stdout.reconfigure(encoding='utf-8')

def ocr_bulk_process(source_folder="downloads_old", output_folder="ocr_output"):
    """
    OCR ไฟล์ทั้งหมดในโฟลเดอร์ downloads_old แบบ bulk process
    """
    if not os.path.exists(source_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {source_folder}")
        return
    
    print(f"🚀 เริ่มต้น OCR ทั้งโฟลเดอร์: {source_folder}")
    print(f"📁 ผลลัพธ์จะบันทึกที่: {output_folder}")
    print("=" * 70)
    
    # สร้างโฟลเดอร์ output
    os.makedirs(output_folder, exist_ok=True)
    
    # สถิติรวม
    total_stats = {
        'total_files': 0,
        'processed_files': 0,
        'error_files': 0,
        'skipped_files': 0
    }
    
    # วนลูปผ่านทุกไฟล์ใน downloads_old
    for root, dirs, files in os.walk(source_folder):
        # หาไฟล์ที่สามารถ OCR ได้
        ocr_files = [f for f in files if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg'))]
        
        if not ocr_files:
            continue
            
        # แสดงข้อมูลโฟลเดอร์ปัจจุบัน
        relative_folder = os.path.relpath(root, source_folder)
        if relative_folder == '.':
            folder_display = source_folder
        else:
            folder_display = f"{source_folder}/{relative_folder}"
            
        print(f"\n📂 กำลังประมวลผล: {folder_display}")
        print(f"   พบไฟล์: {len(ocr_files)} ไฟล์")
        
        folder_stats = process_folder_files(root, source_folder, ocr_files, output_folder)
        
        # อัพเดทสถิติรวม
        total_stats['total_files'] += folder_stats['total_files']
        total_stats['processed_files'] += folder_stats['processed_files']
        total_stats['error_files'] += folder_stats['error_files']
        total_stats['skipped_files'] += folder_stats['skipped_files']
        
        # แสดงสถิติย่อยของโฟลเดอร์
        print(f"   ✅ เสร็จแล้ว: {folder_stats['processed_files']}/{folder_stats['total_files']}")
        if folder_stats['error_files'] > 0:
            print(f"   ❌ ข้อผิดพลาด: {folder_stats['error_files']}")
        if folder_stats['skipped_files'] > 0:
            print(f"   ⏭️  ข้าม (มีแล้ว): {folder_stats['skipped_files']}")
    
    # แสดงสถิติรวมทั้งหมด
    print("\n" + "=" * 70)
    print(f"🎉 เสร็จสิ้น OCR ทั้งโฟลเดอร์: {source_folder}")
    print(f"📊 สถิติรวมทั้งหมด:")
    print(f"  - ไฟล์ทั้งหมด: {total_stats['total_files']}")
    print(f"  - ประมวลผลสำเร็จ: {total_stats['processed_files']}")
    print(f"  - ข้ามไฟล์ (มีแล้ว): {total_stats['skipped_files']}")
    print(f"  - ข้อผิดพลาด: {total_stats['error_files']}")
    print(f"📁 ไฟล์ผลลัพธ์อยู่ที่: {output_folder}")

def process_folder_files(root_folder, source_folder, files, output_folder):
    """ประมวลผลไฟล์ในโฟลเดอร์หนึ่งๆ"""
    stats = {
        'total_files': len(files),
        'processed_files': 0,
        'error_files': 0,
        'skipped_files': 0
    }
    
    for i, file in enumerate(files, 1):
        file_path = os.path.join(root_folder, file)
        
        # สร้างเส้นทางสำหรับไฟล์ output โดยรักษาโครงสร้างโฟลเดอร์
        relative_path = os.path.relpath(file_path, source_folder)
        relative_dir = os.path.dirname(relative_path)
        file_name = Path(file).stem
        
        # สร้างโฟลเดอร์ย่อยใน output (รักษาโครงสร้างเดิม)
        if relative_dir:
            output_dir = os.path.join(output_folder, relative_dir)
        else:
            output_dir = output_folder
        os.makedirs(output_dir, exist_ok=True)
        
        # ชื่อไฟล์ output
        output_file = os.path.join(output_dir, f"{file_name}.txt")
        
        # ตรวจสอบว่าไฟล์ถูก OCR แล้วหรือยัง
        if os.path.exists(output_file):
            print(f"    [{i}/{len(files)}] ⏭️  ข้าม (มีไฟล์แล้ว): {file}")
            stats['skipped_files'] += 1
            continue
        
        print(f"    [{i}/{len(files)}] 🔄 กำลัง OCR: {file}")
        
        try:
            # OCR ไฟล์
            if file.lower().endswith('.pdf'):
                # สำหรับ PDF ต้อง OCR ทีละหน้า
                full_text = ocr_pdf_file(file_path)
            else:
                # สำหรับรูปภาพ
                full_text = ocr_document(
                    pdf_or_image_path=file_path,
                    task_type='structure'
                )
            
            # บันทึกผลลัพธ์
            with open(output_file, 'w', encoding='utf-8') as f:
                f.write(f"ไฟล์: {file}\n")
                f.write(f"เส้นทางเต็ม: {file_path}\n")
                f.write(f"โฟลเดอร์ต้นทาง: {root_folder}\n")
                f.write(f"เส้นทางสัมพันธ์: {relative_path}\n")
                f.write("=" * 50 + "\n\n")
                f.write(full_text)
            
            stats['processed_files'] += 1
            print(f"        ✅ สำเร็จ")
            
        except KeyboardInterrupt:
            print(f"\n⏹️  ผู้ใช้หยุดการทำงาน (Ctrl+C)")
            raise
        except Exception as e:
            stats['error_files'] += 1
            print(f"        ❌ ข้อผิดพลาด: {str(e)}")
            
            # บันทึกไฟล์ error
            error_file = os.path.join(output_dir, f"{file_name}_ERROR.txt")
            with open(error_file, 'w', encoding='utf-8') as f:
                f.write(f"ไฟล์: {file}\n")
                f.write(f"เส้นทางเต็ม: {file_path}\n")
                f.write(f"เส้นทางสัมพันธ์: {relative_path}\n")
                f.write(f"ข้อผิดพลาด: {str(e)}\n")
                f.write("=" * 50 + "\n")
                f.write("ไม่สามารถ OCR ไฟล์นี้ได้")
    
    return stats

def ocr_pdf_file(pdf_path, timeout_seconds=30):
    """OCR ไฟล์ PDF ทีละหน้าและรวมผลลัพธ์ (ลด timeout)"""
    try:
        reader = PdfReader(pdf_path)
        num_pages = len(reader.pages)
        
        ocr_results = []
        
        print(f"        📄 PDF {num_pages} หน้า", end="")
        
        for page_num in range(1, num_pages + 1):
            try:
                print(f" [{page_num}]", end="", flush=True)
                
                # ลองประมวลผลแต่ละหน้าด้วย timeout ที่สั้นลง
                def timeout_handler(signum, frame):
                    raise TimeoutError("หมดเวลารอ OCR")
                
                signal.signal(signal.SIGALRM, timeout_handler)
                signal.alarm(timeout_seconds)  # timeout 30 วินาที
                
                page_text = ocr_document(
                    pdf_or_image_path=pdf_path,
                    task_type='structure',
                    page_num=page_num
                )
                
                signal.alarm(0)  # ยกเลิก timeout
                ocr_results.append(f"\n--- หน้า {page_num} ---\n{page_text}")
                
            except TimeoutError:
                print(f"[T{page_num}]", end="", flush=True)
                ocr_results.append(f"\n--- หน้า {page_num} (หมดเวลา) ---\nหน้านี้ใช้เวลานานเกิน {timeout_seconds} วินาที")
            except Exception as e:
                print(f"[E{page_num}]", end="", flush=True)
                ocr_results.append(f"\n--- หน้า {page_num} (ข้อผิดพลาด) ---\nไม่สามารถประมวลผลได้: {str(e)}")
        
        print("")  # บรรทัดใหม่
        return "\n".join(ocr_results)
        
    except Exception as e:
        return f"ไม่สามารถเปิดไฟล์ PDF ได้: {str(e)}"

def show_preview_structure(source_folder="downloads_old"):
    """แสดงตัวอย่างโครงสร้างที่จะ OCR"""
    print(f"📋 ตัวอย่างโครงสร้างที่จะทำ OCR:")
    print(f"🔍 ต้นทาง: {source_folder}/")
    print(f"📁 ปลายทาง: ocr_output/")
    print("=" * 50)
    
    total_files = 0
    folder_count = 0
    
    for root, dirs, files in os.walk(source_folder):
        ocr_files = [f for f in files if f.lower().endswith(('.pdf', '.png', '.jpg', '.jpeg'))]
        
        if ocr_files:
            relative_path = os.path.relpath(root, source_folder)
            if relative_path == '.':
                display_path = source_folder
            else:
                display_path = relative_path
            
            folder_count += 1
            total_files += len(ocr_files)
            
            print(f"📂 {display_path}/ ({len(ocr_files)} ไฟล์)")
            
            # แสดงไฟล์ตัวอย่าง (แค่ 3 ไฟล์แรก)
            for i, file in enumerate(ocr_files[:3]):
                file_name = Path(file).stem
                print(f"   📄 {file} → {file_name}.txt")
            
            if len(ocr_files) > 3:
                print(f"   📄 ... และอีก {len(ocr_files)-3} ไฟล์")
    
    print("=" * 50)
    print(f"📊 รวม: {folder_count} โฟลเดอร์, {total_files} ไฟล์")
    return total_files > 0

def main():
    source_folder = "downloads_old"
    
    # ตรวจสอบว่ามีโฟลเดอร์ downloads_old หรือไม่
    if not os.path.exists(source_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {source_folder}")
        print("   โปรดตรวจสอบว่าโฟลเดอร์อยู่ในที่ถูกต้อง")
        return
    
    # แสดงตัวอย่างโครงสร้าง
    if not show_preview_structure(source_folder):
        print("❌ ไม่พบไฟล์ที่สามารถ OCR ได้ (PDF, PNG, JPG, JPEG)")
        return
    
    # ถามผู้ใช้ว่าต้องการดำเนินการหรือไม่
    print(f"\n❓ ต้องการเริ่มต้น OCR ทั้งโฟลเดอร์ {source_folder}/ หรือไม่?")
    print("   (กด Enter เพื่อเริ่ม, หรือ Ctrl+C เพื่อยกเลิก)")
    
    try:
        input()
        print("\n🚀 เริ่มต้น OCR...")
        ocr_bulk_process(source_folder, "ocr_output")
        
    except KeyboardInterrupt:
        print("\n\n⏹️  ผู้ใช้ยกเลิกการทำงาน")
        return
    except Exception as e:
        print(f"❌ เกิดข้อผิดพลาด: {str(e)}")
        return
    
    print(f"\n💡 วิธีใช้ผลลัพธ์:")
    print(f"  - ไฟล์ .txt ทั้งหมดอยู่ในโฟลเดอร์ ocr_output/")
    print(f"  - โครงสร้างโฟลเดอร์เหมือนกับต้นฉบับ")
    print(f"  - แต่ละไฟล์มี OCR text พร้อมข้อมูลไฟล์ต้นฉบับ")
    print(f"  - ไฟล์ที่มีปัญหาจะมีชื่อ *_ERROR.txt")
    print(f"  - รันใหม่จะข้ามไฟล์ที่ OCR แล้ว (resume ได้)")

if __name__ == "__main__":
    main()
