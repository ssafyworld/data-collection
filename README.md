# data-collection

SSAFY WORLD 외부 데이터 수집 서버. 개발 관련 공모전을 모아 자기 DB에 저장하고, 게임 게시판에 읽기 전용 API로 준다.

## 요구 사항

- Python 3.13
- PostgreSQL (`infra/`의 `postgres`). 같은 서버에 `ssafyworld_collection` 데이터베이스를 따로 둔다.
- DB 주소는 `localhost` 대신 `127.0.0.1`로 쓴다. `localhost`는 `::1`을 먼저 시도해 Windows에서 연결마다 2분 넘게 걸릴 수 있다.

## 실행

```sh
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements.txt   # Linux: .venv/bin/python
cp .env.example .env
.venv/Scripts/python manage.py migrate
.venv/Scripts/python manage.py fetch_contests
.venv/Scripts/python manage.py runserver 8002
```

- `fetch_contests --dry-run`: 저장하지 않고 남는 글과 제외 이유만 출력
- `createsuperuser` 후 `/admin/`에서 글 숨김·수정 (게임 계정과 별개)

## API

`GET /api/contests/?page=1` — 마감 전이고 숨기지 않은 공모전을 마감일순으로 8개씩 준다. 로그인 없이 읽는다.

```json
{"count": 1, "next": null, "previous": null,
 "results": [{"id": 1, "title": "...", "url": "https://...", "organizer": "...", "deadline": "2026-12-21", "source": "씽굿"}]}
```

## 수집

| 소스 | 방식 |
| --- | --- |
| 위비티 | 목록·상세 HTML |
| 올콘, 씽굿 | 목록 화면이 부르는 내부 API (예고 없이 바뀔 수 있다) |
| 씽유 | 목록·상세 HTML |

- DACON은 자동 요청에 봇 확인을 띄워 수집하지 않는다.
- 일부 사이트 약관은 수집한 정보의 제3자 제공을 금지한다. **혼자 쓰는 환경을 전제로 한다.** 다른 사람에게 공개하려면 소스를 다시 정해야 한다.
- 거르는 것: 교육생 모집, 개발 무관, 참가대상 제한(KDT 참여자 가능하면 남김), 창작 공모, 산출물 없는 아이디어 공모(공공데이터는 남김)
- 한 소스가 실패해도 나머지는 저장하고, 명령은 실패로 끝난다.

## 주기 실행 (서버)

```text
0 9 * * * cd /path/to/data-collection && .venv/bin/python manage.py fetch_contests >> fetch_contests.log 2>&1
```

## 테스트

```sh
.venv/Scripts/python manage.py test apps.board
```
