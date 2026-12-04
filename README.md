# Community Market Skill

제품에 맞는 커뮤니티를 고르고, 실제 원문과 운영 규칙을 분석해 현지어 스토리·소재·실험으로 바꾸는 Codex 스킬입니다. 한국·대만·일본·영어권에서 각각 40개 공개 게시판을 조사했습니다.

## 사용

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/mun-jeong-min/community-market-skill.git ~/.codex/skills/community-market-skill
```

Codex에서 `$community-market-skill`을 선택하고 제품 주소나 설명, 목표 행동, 시장을 전달하세요. Python 3.9 이상으로 후보 검색과 근거 비교를 실행할 수 있습니다.

```bash
python3 scripts/community_market.py audit --minimum-per-region 40 --minimum-pairs-per-region 40
python3 scripts/community_market.py list --region jp --term 'Python' --term '開発'
python3 scripts/community_market.py compare jp-qiita-python
python3 scripts/community_market.py capabilities en-product-hunt
```

- [스킬 시작점](SKILL.md)과 [조사 기준](references/research.md)
- 게시판별 원문과 규정이 담긴 프로필 [한국](references/catalog/kr) · [대만](references/catalog/tw) · [일본](references/catalog/jp) · [영어권](references/catalog/en)
- [스토리와 실험](references/experiments.md) · [계정 연결과 게시](references/publishing.md) · [예제](examples/)
- 테스트 `python3 -m unittest discover -s tests`

`audit`는 게시판 수, 공개 원문 수, 원문을 포함한 프로필 수, 동일 형식·게시일 간격 30일 이내·동일 관측일·공통 지표가 있는 상위/보통 짝의 수를 보여 줍니다. 반응은 조사 당시의 공개 수치입니다. 새 캠페인에서는 최신 규칙, 게시 후 경과 시간, 제품 적합도를 다시 확인합니다.

## 조사 범위

| 시장 | 게시판 | 비교 조건을 충족한 게시판 | 공개 원문 표본 |
|---|---:|---:|---:|
| 한국 | 40 | 40 | 80 |
| 대만 | 40 | 40 | 149 |
| 일본 | 40 | 40 | 89 |
| 영어권 | 40 | 40 | 80 |

예를 들어 같은 형식을 비교해도 게시물에 반응을 모을 수 있었던 기간과 기존 노출은 다릅니다. 각 프로필에는 해당 표본으로 확인할 수 있는 내용과 새 실험에서 다시 확인할 조건을 넣었습니다.
