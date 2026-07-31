# clipboard

Windows용 **슬롯 클립보드 로테이션** 앱.

체크한 슬롯(1·2·4 …)만 Ctrl+V마다 순환해서 시스템 클립보드에 올립니다.

## 실행

```bash
pip install -r requirements.txt
python clipboard_launch.py
```

또는 `start.bat` 더블클릭.

## 사용법

1. 슬롯에 내용 입력 (또는 **클립보드에서 가져오기**)
2. 순환할 칸만 **로테이션 포함** 체크
3. **로테이션 ON**
4. 일반 **Ctrl+V** — 체크 순서로 붙여넣기마다 다음 칸이 클립보드에 올라감

## 파일

| 파일 | 역할 |
|------|------|
| `clipboard_rotate.py` | GUI + Ctrl+V 감지·순환 |
| `clipboard_launch.py` | 단일 실행·기존 창 포커스 |
| `start.bat` | Windows 빠른 실행 |
| `slots.json` | 로컬 저장(깃 제외) |

## Cursor 트리거

로컬 Cursor 규칙: `클립보드` / `클립보드 켜줘` → `clipboard_launch.py` 실행.  
참고 사본: `docs/clipboard-rotate-trigger.mdc`
