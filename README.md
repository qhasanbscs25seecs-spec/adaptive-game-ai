# Adaptive Game AI
 
AI Semester Project, Dr. Sohail Iqbal, NUST SEECS
 
**Team:** Abdullah Hammad (553063), Qarib Hasan (543318)
 
**Video:** `<YouTube link>`
 
A top-down 2D arena game that detects how a player plays (their style) using k-means clustering and adapts the difficulty in real time. It is compared against a fixed difficulty ramp and a rule-based adaptive baseline.
 
---
 
## 1. Problem
 
Games usually offer one fixed difficulty setting, but players differ in both skill and style. Some players are aggressive, some are defensive, and a single setting can feel too hard, too boring or unfair.
 
- **Who it is for:** gamers, and developers who want games that feel fair to different players.
- **Our question:** can a game adapt to *how* a player plays, not only *how well*, and does that feel better than simpler approaches?
 
## 2. AI Technique
 
**Clustering (k-means, scikit-learn).** Each play session is turned into a feature vector, and k-means groups sessions into play styles. The game then changes enemy behaviour to suit the detected style.
 
Why k-means: it needs no labelled data, it is simple and explainable, and it fits a small dataset. The focus of the project is the comparison and evaluation, not a complex model.
 
## 3. Environment
 
A self-built arena game (Python, pygame-ce), with no external assets.
 
- The player moves, attacks and defends.
- Two enemy types spawn and attack the player.
- Goal: survive as long as possible. 
 
**Logged features (per session):**
- Movement per second
- Shots fired per second
- Shots hit / shots fired
- Shots missed
- Percentage of time blocking
- Average distance from enemies
- Distance moved per second
- Percentage of time stationary
- Percentage of time near edges
- Damage taken per second
- Kills per second
- Survival time
- Current health


**Data:** gameplay sessions recorded by the team, friends (human playtests) and scripted bots. Stored in `data/`. Released under the MIT license of this repository.
 
## 4. Game Modes Compared
 
| Mode | Description |
|------|-------------|
| A: Fixed | Difficulty ramps up with time only. No adaptation. |
| B: Rule-based (baseline) | Reacts to performance, for example easier after damage and harder when the player is doing well. |
| C: Style-aware (ours) | Detects style with k-means and adapts enemy mix, spawn rate and aggression. |
 
## 5. How to Run
 
```bash
git clone https://github.com/qhasanbscs25seecs-spec/adaptive-game-ai.git
cd adaptive-game-ai
pip install -r requirements.txt
python <main_file>.py
```
 
> TODO: replace `<main_file>` with the real entry file, and add the commands for bot experiments and the clustering notebook or script.
 
**Requirements:** Python 3.10+, pygame-ce, scikit-learn, pandas, matplotlib.
 
## 6. Evaluation
 
- **Player survey (1 to 5):** fun, frustration and fairness, for each mode.
- **Balance score:** share of 10-second windows where damage taken stays inside a target band.
- **Bot test:** bots with known styles, measuring how often and how quickly the system labels them correctly.
 
## 7. Results
 
> TODO: add charts and tables after experiments. Show A vs B vs C and bot detection accuracy.
 
| Metric | A: Fixed | B: Rule-based | C: Style-aware |
|--------|----------|---------------|----------------|
| Fun (1 to 5) | | | |
| Frustration (1 to 5) | | | |
| Fairness (1 to 5) | | | |
| Balance score | | | |
 
Bot style detection accuracy: `__%`, average detection time: `__ s`
 
## 8. Analysis
 
> TODO: fill in honestly.
 
- **What worked:**
- **What failed:** (for example, mixed-style players being misclassified, or the delay before a style is detected)
- **Limitations:** small number of testers, simple features, short sessions
- **Future work:** more features, more styles, online learning, larger user study
 
## 9. Team Contributions
 
| Member | Contribution |
|--------|--------------|
| Qarib Hasan (543318) | [contributions] |
| Abdullah Hammad (553063) | [contributions] |
 
 
## 10. Credits and References
 
**Libraries:** pygame-ce, scikit-learn, pandas, matplotlib, NumPy.
 
**Papers and sources:**
- Csikszentmihalyi, M. Flow theory.
- Hunicke, R. and Chapman, V. (2004). AI for Dynamic Difficulty Adjustment in Games (the "Hamlet" system).
- Spronck, P. et al. (2006). Adaptive Game AI with Dynamic Scripting.
- Drachen, A. et al. (2009). Player Modeling Using Self-Organization in Tomb Raider: Underworld.
- Yannakakis, G. and Togelius, J. (2011). Experience-Driven Procedural Content Generation.
- Valve. Left 4 Dead "AI Director".
 
> TODO: verify each citation on Google Scholar before submitting. List any public code or tutorials you used.
 
All game code, bots and analysis scripts were written by the team unless stated above.
 
## 11. License
 
MIT License. See [LICENSE](LICENSE).
 
