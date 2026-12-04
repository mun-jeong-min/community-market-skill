# Community Market Skill

제품에 맞는 커뮤니티를 고르고, 실제 원문과 운영 규칙을 분석해 현지어 스토리·소재·실험으로 바꾸는 Codex 스킬입니다. 한국·대만·일본·영어권에서 각각 40개 공개 게시판을 조사했습니다.

## 사용

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/mun-jeong-min/community-market-skill.git ~/.codex/skills/community-market-skill
```

Codex에서 `$community-market-skill`을 선택하고 제품 주소나 설명, 목표 행동, 시장을 전달하세요. Python 3.9 이상으로 후보 검색과 근거 비교를 실행할 수 있습니다.

```bash
python3 scripts/community_market.py audit --minimum-per-region 40 --minimum-pairs-per-region 40 --minimum-breakdown-pairs-per-region 40 --require-period-context
python3 scripts/community_market.py list --region jp --term 'Python' --term '開発'
python3 scripts/community_market.py compare jp-qiita-python
python3 scripts/community_market.py timeline kr-dc-monorail
python3 scripts/community_market.py review-post <profile-id> <strategy.json>
python3 scripts/community_market.py capabilities en-product-hunt
```

- [스킬 시작점](SKILL.md) · [조사 기준](references/research.md) · [게시물별 원문 분석과 적용](references/post-analysis.md)
- 게시판별 원문과 규정이 담긴 프로필 [한국](references/catalog/kr) · [대만](references/catalog/tw) · [일본](references/catalog/jp) · [영어권](references/catalog/en)
- [스토리와 실험](references/experiments.md) · [계정 연결과 게시](references/publishing.md) · [예제](examples/)
- 테스트 `python3 -m unittest discover -s tests`

`audit`는 게시판 수, 공개 원문 수, 동일 형식·게시일 간격 30일 이내·동일 관측일·공통 지표가 있는 상위/보통 짝을 집계합니다. 열 가지 항목을 분석한 표본 수, 양쪽 원문을 분석한 짝의 수, 항목별 관측 상태도 따로 볼 수 있습니다. 새 캠페인에서는 최신 규칙, 게시 후 경과 시간, 제품 적합도를 다시 확인합니다.

`timeline`은 원문마다 게시 전·당일·이후의 공식 공지, 출시, 행사, 주변 글과 외부 배포를 확인한 기간을 보여 줍니다. 일부 날짜만 접근할 수 있는 경우에는 실제 관측 범위를 표시합니다. `review-post`는 이 기록과 제품의 게시 결정을 함께 보여 줍니다.

## 조사 범위

| 시장 | 게시판 | 상위·보통 원문을 모두 분석한 게시판 | 항목별 분석을 기록한 원문 |
|---|---:|---:|---:|
| 한국 | 40 | 40 | 80 |
| 대만 | 40 | 40 | 149 |
| 일본 | 40 | 40 | 89 |
| 영어권 | 40 | 40 | 80 |

예를 들어 같은 형식을 비교해도 게시물에 반응을 모을 수 있었던 기간과 기존 노출은 다릅니다. 각 프로필에는 해당 표본으로 확인할 수 있는 내용과 새 실험에서 다시 확인할 조건을 넣었습니다.

원문 398건에 열 항목을 기록했습니다. 댓글 분석에 공개 본문을 활용한 항목은 323건, 공개 화면에서 댓글이 없음을 확인한 항목은 42건, 본문이나 흐름을 확인하기 어려운 항목은 33건입니다. 조사 당시의 댓글 표시와 나중에 연 원문의 내용이 다른 경우 근거에 각각 기록했습니다.

398건 모두에 기간 기록을 덧붙였습니다. 국토교통부 공청회 공지와 철도 갤러리의 당일 대화, 제품 출시와 다른 채널의 게시, 팬 커뮤니티의 정기 행사처럼 날짜가 있는 정보를 원문별로 연결했습니다. 정해진 날짜를 확인할 수 없는 글이나 당시 보존 자료가 없는 글은 기간 레코드에서 그 한계를 표시합니다.
