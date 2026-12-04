# Loomly Cut 모의 캠페인

가상의 1인 개발 프로젝트로 후보 검색에서 미리보기까지 확인한 예제다. 알려진 제품 설명은 [브리프](brief.json)에 있다. 지원 브라우저, 가격, 로그인, 제품 URL, 서버로 전송되는 정보의 범위는 아직 모른다. 테스트에는 실제 회의 대신 가상 회의 음원을 사용한다.

```bash
python3 scripts/community_market.py init community-campaigns/loomly-cut examples/brief.json
python3 scripts/community_market.py list --region en --term productivity --term launch --limit 5
python3 scripts/community_market.py compare en-product-hunt
python3 scripts/community_market.py review-post kr-okky-feedback examples/okky-post-strategy.json
python3 scripts/community_market.py capabilities en-show-hn
python3 scripts/community_market.py preview examples/product-hunt-plan.json examples/product-hunt-connection.json
```

## 네 시장에서 검토한 경로

| 시장 | 게시판과 실제 근거 | 제품을 적용할 때 |
|---|---|---|
| 한국 | OKKY 피드백의 오프라인 도구 공개 글과 개인 학습 플랫폼 글은 댓글 3건과 0건이었다. 원문 기준 같은 날 10:38과 12:12에 게시됐다. [오프라인 도구](https://cdn.okky.kr/articles/1567962?topic=request-for-comments) · [학습 플랫폼](https://cdn.okky.kr/articles/1567958?topic=request-for-comments) | 가상 녹취의 공개용 클립 만들기 과업에서 사용성이 막히는 곳을 질문한다. 실제 도구의 실행 조건을 먼저 확인하고 운영팀이 안내한 피드백 목적에 맞춘다. |
| 대만 | Mobile01의 Android軟體分享에서 생활 앱 공개 2건은 댓글 1건과 0건이었다. Android 게시판에 맞는 접근인지 제품 지원 환경부터 확인해야 한다. [식재료 앱](https://www.mobile01.com/topicdetail.php?f=423&t=7316404) · [건강 기록 앱](https://www.mobile01.com/topicdetail.php?f=423&t=7319321) | 브라우저 지원이 확인되면 현지 이용자에게 같은 작업을 어떻게 소개할지 테스트 패널에서 검증한다. 제작자 게시 허용 여부가 확인될 때까지 이 채널은 조사용이다. |
| 일본 | izanami의 개인 개발 일기 앱은 의견 2건과 1건이었다. 한 글은 그림 결과물을, 다른 글은 기록 과정에서의 편의를 설명했다. [결과물이 드러나는 앱](https://izanami.dev/post/f8c2a328-1b29-433c-a10b-832bb37d601d) · [입력 편의를 설명한 앱](https://izanami.dev/post/c3b38635-0800-4882-b7e0-714485fcc322) | 단계별 UI와 최종 공유물 중 어떤 화면부터 보여 줄 때 제품 범위가 잘 전달되는지 검증한다. |
| 영어권 | 같은 날 Product Hunt에 올라온 readywhen과 Willow for Android는 공개 점수 279점과 106점이었다. 개인 상황을 설명하는 도입과 단일 작업을 바로 설명하는 도입을 각각 확인했다. [일별 순위](https://www.producthunt.com/leaderboard/daily/2026/12/2) · [readywhen](https://www.producthunt.com/products/readywhen/launches/readywhen-5) · [Willow](https://www.producthunt.com/products/willow-voice/launches/willow-for-android) | 쓸 수 있는 공개 데모가 준비되면 공식 MCP에서 한 건을 미리 보고 출시일을 검토한다. 기존 독자, 제품, 피처드 노출이 다르므로 카피의 효과를 두 제품 점수로 판단하지 않는다. |

Show HN에서도 211점·댓글 82건과 23점·댓글 0건의 데모 소개를 확인했다. 사용자에게 직접 체험할 수 있는 제품이 필요하고 AI 작성·편집 및 자동 게시 금지 규칙이 있어 내부 레퍼런스로만 쓴다. [상위 사례](https://news.ycombinator.com/item?id=50690132) · [보통 사례](https://news.ycombinator.com/item?id=50704833) · [HN 규칙](https://news.ycombinator.com/newsguidelines.html)

## 게시 문구 사전 실험

[OKKY 게시 전략 JSON](okky-post-strategy.json)은 상위·보통 원문에서 배운 점을 제목, 본문, 소재, CTA, 말투, 닉네임과 관계 표시, 시간, 답변 운영, 제품 가설에 연결한다. `review-post`로 선택별 근거와 함께 볼 수 있다.

첫 문장만 공유 직전 상황 A와 작업 순서 B로 바꾼다. 제품 설명, 출시명, 자료, 질문은 유지한다.

| 언어 | A | B |
|---|---|---|
| 한국어 | 동료가 필요로 하는 회의 30초를 찾았는데, 바로 옆에 공유하면 안 될 내용이 들어 있더라고요. | 회의 녹취에서 필요한 부분을 자르고, 민감한 대화를 가린 다음 공유할 클립을 확인하는 흐름입니다. |
| 대만 번체 | 好不容易找到同事要的那段會議錄音，才發現前後還有不適合分享的內容。 | 先從會議錄音剪出需要的片段，再遮掉敏感的內容，最後確認要分享的版本。 |
| 일본어 | 同僚に送りたい会議の30秒を見つけたら、そのすぐ隣に共有できない話が入っていました。 | 会議の録音から必要な部分を切り出し、伏せたい箇所を隠してから、共有するクリップを確認します。 |
| 영어 | You find the 30 seconds from a meeting that your teammate needs, then remember the bit next to it shouldn’t be shared. | Pick a clip from a meeting recording, hide the sections you need to keep private, then check what you’re about to share. |

**영어 공통 본문**

> I’m the solo maker of Loomly Cut. It lets you trim a meeting recording in your browser and hide sensitive sections locally before sharing the clip.
>
> If you try it on a sample recording, what would you want to double-check before sharing the result?

회의 공유 경험이 있는 테스트 참여자를 두 그룹에 배정한다. 데모를 보여 주기 전에 두 가지 제품 기능을 모두 이해했는지 측정한다. 로컬 처리 범위를 어디까지로 이해했는지 별도로 기록한다. 실제 출시가 승인되면 거기서 고른 한 가지 안을 쓰고 출시 후 24시간에 과업이나 제품과 관련된 댓글을 관측한다. 기본 CTA는 어떤 부분을 확인하고 싶은지 묻는 질문이다. 제품 URL과 가상 녹취 데모가 준비되기 전 예제의 규칙 검토는 `unclear`로 둔다.
