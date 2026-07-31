# clipboard

Windows용 **슬롯 클립보드 로테이션** 앱 (decision-support 워크플로용 로컬 유틸).

체크한 슬롯(1·2·4 …)만 Ctrl+V마다 순환해서 시스템 클립보드에 올립니다.
투자 자문·자동 주문·수익 보장 기능이 **아닙니다**.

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

### 빠른 연속 붙여넣기 (paste-gate)

Ctrl+V를 너무 빠르게 연속으로 누르면, OS가 아직 이전 클립보드를 읽는 동안 슬롯이
여러 칸 건너뛰어 **내용이 꼬일** 수 있습니다.

이 버전은 **한 번의 붙여넣기 주기당 슬롯 1칸만** 전진하고, 직후 약 **0.2초** 동안
추가 Ctrl+V 감지를 무시합니다 (fail-closed).  
같은 칸이 반복되면 간격을 두고 다시 붙여넣으세요.

킬스위치: **로테이션 ON** 해제 또는 앱 종료.

## 파일

| 파일 | 역할 |
|------|------|
| `clipboard_rotate.py` | GUI + Ctrl+V 폴링 |
| `rotation_engine.py` | 순환·paste-gate 코어 |
| `clipboard_launch.py` | 단일 실행·기존 창 포커스 |
| `start.bat` | Windows 빠른 실행 |
| `slots.json` | 로컬 저장(**깃 제외** — 개인 프롬프트 가능) |
| `test_rotation_engine.py` | 단위 테스트 |
| `scripts/e2e_paste_gate.py` | 실기기 Tk/클립보드 E2E |

## 검증

```bash
python -m pytest test_rotation_engine.py -v
python scripts/e2e_paste_gate.py
```

## 공유·다인 전제

이 앱은 **머신 로컬 클립보드**만 다룹니다. 계정/세션/클라우드 positions가 없습니다.
`slots.json`을 남과 공유하거나 커밋하지 마세요.

## Cursor 트리거

로컬 Cursor 규칙: `클립보드` / `클립보드 켜줘` → `clipboard_launch.py`.  
참고: `docs/clipboard-rotate-trigger.mdc`

## 롤백

문제 시 GitHub에서 revert PR, 또는 로컬에서 로테이션 OFF / 앱 종료.
