import os
from pathlib import Path
import time

def analyze_all_files(output_folder="ocr_output_old_2"):
    """วิเคราะห์ไฟล์ทั้งหมดและจัดกลุ่ม"""
    print(f"🔍 วิเคราะห์ไฟล์ทั้งหมดใน: {output_folder}")
    print("=" * 70)
    
    if not os.path.exists(output_folder):
        print(f"❌ ไม่พบโฟลเดอร์: {output_folder}")
        return
    
    file_categories = {
        'success': [],           # OCR สำเร็จ มีเนื้อหาเยอะ
        'signal_error': [],      # signal thread error
        'general_error': [],     # error ทั่วไป
        'very_short': [],        # สั้นมาก < 500 ตัวอักษร
        'short': [],             # สั้น 500-1000 ตัวอักษร
        'suspicious': [],        # น่าสงสัย (มีแต่ header ไม่มีเนื้อหา)
        'other_error': []        # error อื่นๆ
    }
    
    total_files = 0
    
    print("กำลังสแกนไฟล์... (อาจใช้เวลาสักครู่)")
    
    for root, dirs, files in os.walk(output_folder):
        for file in files:
            if file.endswith('.txt'):
                file_path = os.path.join(root, file)
                total_files += 1
                
                if total_files % 100 == 0:
                    print(f"  ตรวจสอบแล้ว: {total_files} ไฟล์...", end="\r")
                
                try:
                    with open(file_path, 'r', encoding='utf-8') as f:
                        content = f.read()
                    
                    file_size = len(content)
                    
                    # ตรวจสอบ error ชัดเจน
                    if "signal only works in main thread" in content:
                        file_categories['signal_error'].append((file_path, file_size))
                    elif "ไม่สามารถประมวลผลได้" in content:
                        file_categories['general_error'].append((file_path, file_size))
                    elif "ข้อผิดพลาด:" in content or "Error:" in content:
                        file_categories['other_error'].append((file_path, file_size))
                    
                    # ตรวจสอบความยาวเนื้อหา
                    elif file_size < 500:
                        # ไฟล์สั้นมาก - ตรวจสอบว่ามีเนื้อหา OCR จริงหรือไม่
                        lines = content.split('\n')
                        # นับบรรทัดที่ไม่ใช่ header
                        content_lines = [l for l in lines if l.strip() and not l.startswith('ไฟล์:') and not l.startswith('เส้นทาง') and not l.startswith('โฟลเดอร์') and not l.startswith('=')]
                        
                        if len(content_lines) < 3:  # มีเนื้อหาน้อยกว่า 3 บรรทัด
                            file_categories['very_short'].append((file_path, file_size))
                        else:
                            file_categories['success'].append((file_path, file_size))
                    
                    elif file_size < 1000:
                        file_categories['short'].append((file_path, file_size))
                    
                    else:
                        # ตรวจสอบว่ามีเนื้อหาจริงหรือแค่ header
                        lines = content.split('\n')
                        content_lines = [l for l in lines if l.strip() and not l.startswith('ไฟล์:') and not l.startswith('เส้นทาง') and not l.startswith('โฟลเดอร์') and not l.startswith('=')]
                        
                        if len(content_lines) < 10:  # มีเนื้อหาน้อยมาก แม้ไฟล์จะยาว
                            file_categories['suspicious'].append((file_path, file_size))
                        else:
                            file_categories['success'].append((file_path, file_size))
                
                except Exception as e:
                    file_categories['other_error'].append((file_path, 0))
    
    print(f"\n✅ วิเคราะห์เสร็จสิ้น: {total_files} ไฟล์")
    print("\n" + "=" * 70)
    print("📊 สรุปผลการวิเคราะห์:")
    print("=" * 70)
    print(f"✅ OCR สำเร็จ (มีเนื้อหาดี):     {len(file_categories['success']):>5} ไฟล์")
    print(f"🔴 Signal thread error:          {len(file_categories['signal_error']):>5} ไฟล์")
    print(f"⚠️  Error ทั่วไป:                  {len(file_categories['general_error']):>5} ไฟล์")
    print(f"❌ Error อื่นๆ:                   {len(file_categories['other_error']):>5} ไฟล์")
    print(f"📭 ไฟล์สั้นมาก (<500 chars):     {len(file_categories['very_short']):>5} ไฟล์")
    print(f"📄 ไฟล์สั้น (500-1000 chars):    {len(file_categories['short']):>5} ไฟล์")
    print(f"🤔 ไฟล์น่าสงสัย (เนื้อหาน้อย):   {len(file_categories['suspicious']):>5} ไฟล์")
    print("=" * 70)
    
    # คำนวณไฟล์ที่มีปัญหา
    problem_files = (
        len(file_categories['signal_error']) +
        len(file_categories['general_error']) +
        len(file_categories['other_error']) +
        len(file_categories['very_short']) +
        len(file_categories['suspicious'])
    )
    
    print(f"\n🎯 สรุป:")
    print(f"  - ไฟล์ที่ OCR ได้ดี: {len(file_categories['success'])} ไฟล์ ({len(file_categories['success'])/total_files*100:.1f}%)")
    print(f"  - ไฟล์ที่มีปัญหา: {problem_files} ไฟล์ ({problem_files/total_files*100:.1f}%)")
    
    return file_categories

def show_samples(file_categories, category, limit=5):
    """แสดงตัวอย่างไฟล์ในแต่ละกลุ่ม"""
    if category not in file_categories or len(file_categories[category]) == 0:
        print(f"ไม่มีไฟล์ในกลุ่ม '{category}'")
        return
    
    category_names = {
        'success': '✅ OCR สำเร็จ',
        'signal_error': '🔴 Signal Error',
        'general_error': '⚠️ Error ทั่วไป',
        'very_short': '📭 ไฟล์สั้นมาก',
        'short': '📄 ไฟล์สั้น',
        'suspicious': '🤔 ไฟล์น่าสงสัย',
        'other_error': '❌ Error อื่นๆ'
    }
    
    print(f"\n{category_names.get(category, category)} - ตัวอย่าง {limit} ไฟล์แรก:")
    print("-" * 70)
    
    for i, (file_path, size) in enumerate(file_categories[category][:limit], 1):
        rel_path = os.path.relpath(file_path, "ocr_output_old_2")
        print(f"{i}. {rel_path}")
        print(f"   ขนาด: {size} ตัวอักษร")
        
        # แสดงเนื้อหาบางส่วน
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            # แสดงบรรทัดที่ 5-10 (ข้าม header)
            lines = content.split('\n')
            preview_lines = lines[5:10] if len(lines) > 5 else lines[:5]
            if preview_lines:
                print(f"   ตัวอย่าง: {' '.join(preview_lines)[:100]}...")
        except:
            pass
        print()

def export_problem_files(file_categories, output_folder="ocr_output_old_2"):
    """ส่งออกรายชื่อไฟล์ที่มีปัญหา"""
    print("\n💾 ส่งออกรายชื่อไฟล์ที่มีปัญหา...")
    
    # รวมไฟล์ที่มีปัญหาทั้งหมด
    all_problem_files = []
    
    for category in ['signal_error', 'general_error', 'other_error', 'very_short', 'suspicious']:
        for file_path, size in file_categories[category]:
            all_problem_files.append((file_path, category, size))
    
    if len(all_problem_files) == 0:
        print("❌ ไม่มีไฟล์ที่มีปัญหา")
        return
    
    # บันทึกรายชื่อไฟล์ที่มีปัญหา
    output_file = "problem_files_complete.txt"
    with open(output_file, 'w', encoding='utf-8') as f:
        f.write(f"รายชื่อไฟล์ที่มีปัญหาทั้งหมด\n")
        f.write(f"จำนวน: {len(all_problem_files)} ไฟล์\n")
        f.write(f"วันที่: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write("=" * 70 + "\n\n")
        
        for i, (file_path, category, size) in enumerate(all_problem_files, 1):
            rel_path = os.path.relpath(file_path, output_folder)
            f.write(f"{i}. [{category}] {rel_path}\n")
            f.write(f"   ขนาด: {size} ตัวอักษร\n")
            
            # อ่านเส้นทางไฟล์ต้นฉบับ
            try:
                with open(file_path, 'r', encoding='utf-8') as ef:
                    content = ef.read()
                    for line in content.split('\n'):
                        if 'เส้นทางเต็ม:' in line:
                            f.write(f"   {line.strip()}\n")
                            break
            except:
                pass
            f.write("\n")
    
    print(f"✅ บันทึกรายชื่อไฟล์ที่: {output_file}")
    
    # บันทึกเฉพาะเส้นทางไฟล์ต้นฉบับ
    original_file = "original_problem_files.txt"
    with open(original_file, 'w', encoding='utf-8') as f:
        f.write(f"รายชื่อไฟล์ต้นฉบับที่ต้อง re-process\n")
        f.write(f"จำนวน: {len(all_problem_files)} ไฟล์\n")
        f.write("=" * 70 + "\n\n")
        
        for file_path, category, size in all_problem_files:
            try:
                with open(file_path, 'r', encoding='utf-8') as ef:
                    content = ef.read()
                    for line in content.split('\n'):
                        if 'เส้นทางเต็ม:' in line:
                            original_path = line.replace('เส้นทางเต็ม:', '').strip()
                            f.write(f"{original_path}\n")
                            break
            except:
                pass
    
    print(f"✅ บันทึกไฟล์ต้นฉบับที่: {original_file}")

def main():
    print("🔧 เครื่องมือวิเคราะห์ไฟล์ OCR แบบละเอียด")
    print("=" * 70)
    
    # 1. วิเคราะห์ไฟล์ทั้งหมด
    file_categories = analyze_all_files("ocr_output_old_2")
    
    if not file_categories:
        return
    
    # 2. แสดงตัวอย่างแต่ละกลุ่ม
    print("\n" + "=" * 70)
    print("📋 ตัวอย่างไฟล์แต่ละกลุ่ม")
    print("=" * 70)
    
    # แสดงตัวอย่างไฟล์ที่มีปัญหา
    for category in ['signal_error', 'general_error', 'very_short', 'suspicious', 'other_error']:
        if len(file_categories[category]) > 0:
            show_samples(file_categories, category, limit=3)
    
    # 3. ถามว่าต้องการส่งออกไหม
    export = input("\n❓ ต้องการส่งออกรายชื่อไฟล์ที่มีปัญหาทั้งหมดไหม? (y/n): ").strip().lower()
    if export == 'y':
        export_problem_files(file_categories)
    
    print("\n✅ เสร็จสิ้น")

if __name__ == "__main__":
    main()