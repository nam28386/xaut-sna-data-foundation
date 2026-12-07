# Cài đặt Observatory

Dùng Git, uv và Python 3.12. Bản khóa được kiểm trên Linux x86_64 với uv 0.13.9 và Python 3.12.14. Quyền clone do GitHub cấp cho repository private. Dùng Git credential manager, SSH key đã được phép hoặc credential helper hiện có.

## Linux

```bash
git clone --branch xaut/sna-observatory-release-candidate https://github.com/nam28386/xaut-sna-data-foundation.git
cd xaut-sna-data-foundation
bash setup.sh
bash start.sh fixture
```

Mở `http://127.0.0.1:8765/`. Dừng bằng Ctrl+C. Manifest và Parquet fixture nằm trong thư mục tạm do CLI tạo và có nhãn tổng hợp. Có thể giữ fixture riêng với `uv run --locked python -m observatory demo --fixture --root "/tmp/XAUT demo"`.

## Windows qua WSL2

Từ PowerShell có quyền phù hợp, cài Ubuntu WSL2 theo tài liệu Microsoft, khởi động lại nếu hệ thống yêu cầu, rồi cài Git và uv trong distro:

```powershell
wsl --install -d Ubuntu
wsl --distribution Ubuntu --exec bash -lc 'command -v git; command -v uv'
```

Trong Ubuntu, cài uv từ hướng dẫn chính thức nếu chưa có. Clone vào filesystem Linux:

```bash
cd ~
git clone --branch xaut/sna-observatory-release-candidate https://github.com/nam28386/xaut-sna-data-foundation.git
cd xaut-sna-data-foundation
bash setup.sh
bash start.sh fixture
```

Có thể dùng launcher PowerShell trên bản checkout qua UNC WSL, thay `<linux-user>` bằng tên tài khoản Ubuntu:

```powershell
$Repo = "/home/<linux-user>/xaut-sna-data-foundation"
$Scripts = '\\wsl.localhost\Ubuntu' + $Repo.Replace('/', '\')
& "$Scripts\setup.ps1" -Distribution Ubuntu -RepoPath $Repo
& "$Scripts\start.ps1" -Distribution Ubuntu -RepoPath $Repo -Port 8765
```

WSL2 dùng filesystem Linux, ví dụ dưới `/home`, để có advisory flock, hard link và fsync thư mục. Bài nghiệm thu thực chạy trên Linux. Launcher WSL2 được cung cấp, chưa chạy trên Windows trong phiên này. Native Windows dừng rõ tại tầng storage vì chưa xác minh locking và recovery tương đương. [Cài uv](https://docs.astral.sh/uv/getting-started/installation/) · [Cài WSL](https://learn.microsoft.com/windows/wsl/install)
