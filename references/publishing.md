# 계정 연결과 게시

## 연결 방식

`python3 scripts/community_market.py capabilities <profile-id>`에서 해당 게시판의 정책과 공식 연동 경로를 조회한다. 여기서 말하는 지원은 인터페이스의 존재다. 연결 완료는 실제 계정을 확인한 뒤 기록한다. 승인 여부는 게시판 용도, 사용 계정의 권한, 운영자의 자동화 정책 세 가지를 함께 검토한다.

| 경로 | 실행 방식 | 확인 항목 |
|---|---|---|
| 네이버 카페 | 공식 네이버 로그인 OAuth와 카페 글쓰기 API. CLI `naver-cafe` | 등록 앱의 카페 글쓰기 권한, 회원 가입 상태, 숫자형 카페·메뉴 ID, 메뉴 쓰기 자격. 공식 URL이 `/cafes/<club_id>/menus/<menu_id>` 형태인 실제 게시판을 카탈로그에 등록한다. [공식 카페 API](https://developers.naver.com/docs/login/cafe-api/cafe-api.md) |
| Qiita | 공식 OAuth 또는 승인 받은 토큰. CLI `qiita` | `read_qiita`·`write_qiita` 범위와 발행 태그를 확인한다. 실제 기술적 내용과 주제 규칙, 제품 관계 표기가 필요하다. [Qiita API](https://qiita.com/api/v2/docs) |
| Discourse | 대상 사이트의 개인용 User API Key. CLI `discourse` | 사이트 운영자의 `write` 허용과 계정·카테고리 권한을 확인한다. 운영자가 허용한 공식 발급 흐름을 이용해 받은 키를 환경 변수로 전달한다. [사용자 키 명세](https://meta.discourse.org/t/user-api-keys-specification/48536) · [게시 API](https://docs.discourse.org/) |
| Reddit | 해당 목적의 승인된 OAuth 앱과 현지 규칙. CLI `reddit` | API 접근 사전 승인, 상업적 데이터 사용 허가, 자동화 표기와 사용하는 계정에 대한 정책, 서브레딧별 허용 여부를 확인한다. 앱의 승인 없이 OAuth 절차를 진행하지 않는다. [Responsible Builder Policy](https://support.reddithelp.com/hc/en-us/articles/42728983564564-Responsible-Builder-Policy) · [Data API 명세](https://www.reddit.com/dev/api/) |
| Product Hunt | 공식 MCP 연결로 로그인, 초안, 이미지, 미리보기, 확정. 연결된 에이전트에서 도구를 사용한다. | 초안 계정과 출시 일정, 제출 권한을 확인한다. 서버 미리보기가 만들어진 뒤 사용자의 승인에 맞는 후속 작업 여부를 판단한다. [공식 설치와 로그인](https://www.producthunt.com/mcp/install) |
| Zenn | 사용자가 연결한 GitHub 저장소에서 파일을 쓰고 프리뷰한다. 등록된 브랜치에 승인된 글을 반영하면 공식 동기화가 실행된다. | 저장소, 동기화 브랜치, `published` 속성, 저자, 공식 가이드라인, 배포 기록. 다른 브랜치 초안은 공개 권한으로 해석하지 않는다. [공식 GitHub 연동](https://zenn.dev/zenn/articles/connect-to-github) |
| Tsukutta | 공식 MCP의 앱 등록 경로. 승인된 공개 데모 URL 등 사용자가 공개하기로 선택한 자료를 쓴다. | 계정의 발행 토큰, 타입별 요구사항, 공개 범위, 제목과 링크를 검토한다. 코드나 파일 업로드는 사용자가 파일 범위까지 명시적으로 승인한 경우에 한한다. [공식 MCP 설치·토큰](https://tsukutta.app/en/guide/mcp) |
| note pro | 기업 계정의 공식 MCP로 초안·이미지·통계와 확인 후 발행을 처리한다. | 공식 지원 클라이언트에서 note에 로그인해 권한을 부여한다. 기업 플랜 및 멤버 권한이 필요하다. [공식 설정](https://www.help-note.com/hc/ja/articles/64646461497881) |
| 전용 연동 경로가 없는 게시판 | 공식 사이트에서 로그인 후 검토본으로 수동 게시한다. CLI `manual`은 최종 본문, 계정명과 게시판 링크를 전달한다. | 작성이 허용된 정확한 게시 공간, 로그인, 작성 권한, 승인된 초안. 쿠키 수집, CAPTCHA 처리, 가입 자동화에는 의존하지 않는다. |

게시판별 체크 결과는 계정 이름이나 별칭, 사이트와 그룹, 권한 확인 날짜, 리소스 URI만 저장한다. 비밀번호, 토큰, 브라우저 세션 값은 캠페인 폴더와 공유 로그에 남기지 않는다. API가 있는 사이트도 하위 게시판이 자동화 또는 AI 편집을 금지하면 운영 규칙을 따로 반영한다. 예를 들면 클리앙 기업회원 직접홍보, Dcard 공식 상업 협업, 퀘이사존 공식 후원사 경로는 일반 게시판과 다른 절차다. [클리앙 직접홍보 안내](https://www.clien.net/service/board/rule/10707409) · [Dcard 상업 콘텐츠 공지](https://www.dcard.tw/f/announcement/p/234243656.dcard) · [퀘이사존 운영규칙](https://quasarzone.com/bbs/qf_cmr/views/1660239)

## CLI 로그인

네이버 카페·Qiita·승인된 Reddit 앱은 등록한 콜백 주소를 `http://127.0.0.1:8765/callback`으로 설정하고, 등록 앱 ID와 시크릿을 OS 비밀 저장소나 현재 셸 환경으로 공급한다. `COMMUNITY_MARKET_CLIENT_ID`와 `COMMUNITY_MARKET_CLIENT_SECRET` 환경 변수 이름을 쓴다. Qiita는 등록된 앱의 콜백으로 돌아온다. 브라우저 사용자와 CLI가 같은 컴퓨터에서 실행되도록 한다.

```bash
python3 scripts/community_market.py oauth-login <connection.json>
python3 scripts/community_market.py check-account <connection.json>
```

CLI가 표시한 공식 주소를 사용자 브라우저에서 열어 동의한 뒤 CLI에 확인된 계정 ID를 연결 설정에 사용한다. 계정 ID를 알고 있으면 연결 설정의 `account`를 먼저 채워 기대한 계정만 연결한다. Reddit에서 이미 승인 받은 앱을 연결할 때 `--approved-reddit-app`를 덧붙인다. 로그인으로 얻은 접근 토큰은 운영자 전용 `~/.config/community-market-skill/credentials/`에 저장된다. 토큰이 만료되면 재로그인한다. 기존에 받은 토큰을 쓸 때는 `token_env` 필드에 환경 변수 이름을 설정하고 비밀 값은 환경으로 공급한다. Discourse는 이 설정을 이용한다.

연결 JSON의 필수 필드는 `profile_id`, `provider`, `account`, `target`이다. `target`은 네이버 `{"club_id":123,"menu_id":4}`, Qiita `{"tags":["Python"]}`, Discourse `{"origin":"https://forum.example.org","category_id":12}`, Reddit `{"subreddit":"Example","flair_id":"optional-flair-id"}`, 수동 `{}` 형태다. Qiita는 프로필에 포함된 태그를 포함한다. 공식 승인과 자격은 별개로 확인한다.

## 미리보기부터 관측까지

1. 계획 JSON에 `profile_id`, `experiment_id`, `variant`(A/B), `draft`(제목 `title`, 본문 `body`, 본문에도 적은 제품 관계 `disclosure`, 이미지·링크 목록 `assets`, `authorship`), `rule_review`(`decision`, `checked_at`, `url`, `notes`, `automation`)를 쓴다. 작성 주체 기본값은 `agent_assisted`다. `scheduled_at_utc`는 예정 시각이 있는 경우에 넣는다. 규칙 결정 값은 `permitted`, `prohibited`, `unclear`다. 예약 값은 시간이 도래하기 전 CLI 발행을 막는다.
2. `preview`를 실행하고 사용자에게 정확한 계정·게시판·본문·소재·시각을 보여 준다. 사용자가 승인한 미리보기 해시를 보관한다. 도구를 쓸 때는 아래의 해시를 추정하지 말고 실제 결과에서 확인한다.
3. 승인 범위에 게시가 포함되면 `dispatch`로 한 건을 실행한다. 비텍스트 첨부는 Product Hunt 등 실제로 첨부를 지원하는 공식 경로나 사용자가 글쓰기 화면에서 사용한다. CLI 서버에 반복 예약을 설치하는 경우 사용자가 허용한 예약 실행기에 승인된 작업 하나만 연결하고 실제 예약 ID를 캠페인에 기록한다.
4. SQLite 상태 파일은 캠페인 전체에서 동일한 경로를 사용한다. `dispatch-status`로 특정 미리보기의 상태를 확인한다. `published`는 URL과 ID를 보관한다. `sending`, `needs_reconciliation`, `manual_handoff` 상태이면 최근 글 목록·프로필·공식 상태에서 이미 전송되었는지 확인한다. 원 글을 찾으면 동일 계정과 본문임을 대조한 뒤 `reconcile`로 기록한다. 공식적인 전송 실패가 확인돼 새 시도가 승인된 경우에만 새로운 실행을 준비한다.
5. 게시물 주소·ID·UTC 및 현지 시간·초안 버전·실험 조건을 보관하고 경과시간에 맞춰 공개 반응과 권한 있는 제품 분석을 읽는다.

```bash
python3 scripts/community_market.py preview <plan.json> <connection.json>
python3 scripts/community_market.py dispatch <plan.json> <connection.json> --approve <approved-digest> --state <campaign-dir>/dispatch.sqlite3
python3 scripts/community_market.py dispatch-status --state <campaign-dir>/dispatch.sqlite3 <approved-digest>
python3 scripts/community_market.py reconcile --state <campaign-dir>/dispatch.sqlite3 <approved-digest> <verified-receipt.json>
```

확인한 게시 기록 JSON에는 실제 `url`, `post_id`, `confirmed_by`를 넣는다. 수동 게시 기록에는 확인한 작성자 `account`와 오프셋을 포함한 게시 시각 `posted_at`도 넣는다. 첫 수동 전달은 `manual_handoff` 상태와 검토본을 반환한다. 동일 미리보기의 다음 실행은 저장 상태를 반환한다. 공식 페이지에서 게시물과 일치 여부를 확인한 뒤 상태 파일에 `reconcile`로 기록한다. Reddit 수동 기록은 서브레딧과 게시물 ID를 링크와 대조한다.

공식 API에서 본인 게시물의 수치를 볼 수 있는 Qiita·Discourse·승인된 Reddit 연결은 `observe`로 공개 시각과 지표를 얻는다. 응답의 게시자와 대상 게시판을 연결 정보와 검증한다. 이 명령이 돌려준 JSON 행을 캠페인 관측 배열에 추가한다. Naver Cafe 등의 수치는 공식 화면에서 제공되는 조건을 확인하여 기록한다.

```bash
python3 scripts/community_market.py observe <connection.json> <post-id> --experiment-id <id> --variant A
```
