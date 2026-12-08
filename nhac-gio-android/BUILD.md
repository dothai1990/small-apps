# Đóng gói APK "Nhắc giờ"

Ứng dụng Android thuần Java (không AndroidX, không Gradle). Cùng quy trình với `hanzi-game\android`.

## Build lại

Chạy trong Git Bash:

```bash
cd /d/Users/thaidv/nhac-gio-android
bash build.sh            # versionCode 1, versionName 1.0
bash build.sh 2 1.1      # bản mới: tăng versionCode (số nguyên) và versionName
```

Kết quả: `build\nhac-gio.apk` (đã zipalign và ký). Script chạy lần lượt aapt2, javac, d8, zipalign, apksigner, rồi tự kiểm tra chữ ký.

Cần sẵn:

- JDK 11 ở `C:\Program Files\Java\jdk-11`
- SDK tối thiểu ở `D:\Users\thaidv\android-sdk-mini\android-13` (đổi bằng biến `SDK`)
- Keystore dùng chung ở `D:\Users\thaidv\touch-game-android\keystore` (đổi bằng biến `KSDIR`, không chép vào dự án)

Kiểm tra thêm:

```bash
S=/d/Users/thaidv/android-sdk-mini/android-13
"$S/aapt2.exe" dump badging build/nhac-gio.apk
java -jar "$S/lib/apksigner.jar" verify --verbose build/nhac-gio.apk
```

## Cài lên điện thoại

1. Chép `build\nhac-gio.apk` sang điện thoại (cáp USB, Zalo, Drive...).
2. Mở file APK. Nếu máy chặn, bật cho phép cài từ nguồn này rồi cài.
3. Cài đè bản cũ: build với versionCode lớn hơn bản đang cài, cùng keystore.

## Thiết lập lần đầu trên Xiaomi

Mở app, bấm "Cài đặt máy" và làm lần lượt: cho phép tự khởi động, không giới hạn pin, cho phép thông báo, kiểm tra giọng đọc tiếng Việt. Sau đó khoá app trong màn hình ứng dụng gần đây.

## Ghi chú

- Dữ liệu lần nhắc lưu dạng JSON trong SharedPreferences; bản thu ở `files/rec_<id>.m4a`.
- Chưa chạy thử trên máy thật hoặc máy ảo (máy build không có).
