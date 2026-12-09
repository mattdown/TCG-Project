using System.Collections;
using System.Collections.Generic;
using DG.Tweening;
using Tcg.Protocol;
using Tcg.View;
using TMPro;
using UnityEngine;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace Tcg.Board
{
    /// <summary>
    /// The landscape board (docs/client-design.md, "Layout"), designed at 1280x720. Renders a
    /// server state as it is: card GameObjects are keyed by uid so they survive zone changes, and
    /// what an action did (damage, defeats, hero damage, cards moving) is animated from the
    /// action record's result, as the server reports it.
    /// </summary>
    public class BoardView : MonoBehaviour
    {
        const float FieldScale = 0.96f;
        const float RowGap = 14f;     // room for the stat badges, which poke out past the card's sides
        const float MinRowGap = 6f;   // a crowded row closes its gaps to this before its cards shrink
        const float RowClearance = 10f;  // between a row and the HUD beside it
        const int MaxUnits = 7;
        /// <summary>A full row at full size, for the drop zone around your row.</summary>
        public static Vector2 RowSize => new Vector2(MaxUnits * CardView.Width * FieldScale + (MaxUnits - 1) * RowGap,
            CardView.Height * FieldScale);
        const float HandStep = 118f;
        const float HandMaxWidth = 700f;
        const float BackVisible = 62f;     // how far the opponent's hand hangs into the board
        const float BackMaxWidth = 520f;   // narrower than yours, clear of their mana in the top right
        const float Move = 0.3f;
        const float BashGap = 26f;      // between attacker and target as it lines up
        const float BashOverlap = 22f;  // how far the attacker's edge sinks into the target on impact
        const float SpotlightScale = 1.7f;
        const float PeekScale = 1.6f;    // a hand card read large
        const float PeekBottom = 6f;     // its bottom edge, above the screen's
        const float PeekMove = 0.12f;    // quick, so sliding along the hand keeps up

        public UiTheme Theme;
        [Tooltip("The painted mana crystal, full and spent.")]
        public Sprite ManaFull, ManaEmpty;

        [Header("Cards")]
        public CardView CardPrefab;
        public RectTransform OpponentUnits, HumanUnits, Hand, OpponentBacks;
        public GameObject CardBackTemplate;

        [Header("Opponent bar")]
        [Tooltip("The enemy hero's panel: the attack_hero target.")]
        public RectTransform OpponentHero;
        [Tooltip("The name on the hero panel's banner.")]
        public TMP_Text OpponentNameText;
        [Tooltip("Deck and hand counts, beside the panel.")]
        public TMP_Text OpponentInfoText;
        public RectTransform OpponentHealthFill;
        public TMP_Text OpponentHealthText;
        public RectTransform OpponentCrystals;
        public TMP_Text OpponentManaText;

        [Header("Your side")]
        public RectTransform HumanHero;
        public TMP_Text HumanNameText;
        public TMP_Text HumanInfoText;
        public RectTransform HumanHealthFill;
        public TMP_Text HumanHealthText;
        public RectTransform HumanCrystals;
        public TMP_Text HumanManaText;
        public TMP_Text TurnText;
        public Button EndTurnButton;
        public TMP_Text EndTurnLabel;
        [Tooltip("Pulses behind END TURN when there's nothing else left to do.")]
        public Image EndTurnGlow;
        [Tooltip("Opens the help screen: how to read a card, the keywords and the classes.")]
        public Button HelpButton;
        [Tooltip("The second player's one-off +1 mana, shown while its action is legal.")]
        public Button SpareSporeButton;
        public TMP_Text SpareSporeLabel;

        [Header("Messages")]
        public TMP_Text MessageText;

        /// <summary>Gets taps and drags from every card on the board.</summary>
        public ICardInputHandler InputHandler { get; set; }
        public GameState State { get; private set; }
        public IReadOnlyDictionary<string, CardDef> Defs { get; private set; }
        public string OpponentName { get; private set; } = "";
        public RectTransform Root => (RectTransform)transform;
        public int HeroHealth => State != null && State.hero_health > 0 ? State.hero_health : 30;

        /// <summary>The action log's strip down the left edge, which rows of units keep clear of.</summary>
        public RectTransform LogStrip { get; set; }

        /// <summary>Above the cards: dragged cards, arrows and effects.</summary>
        public RectTransform TopLayer { get; private set; }

        readonly Dictionary<int, CardView> _cards = new Dictionary<int, CardView>();
        readonly Dictionary<int, string> _zoneOf = new Dictionary<int, string>();
        readonly Dictionary<int, Vector3> _spawnAt = new Dictionary<int, Vector3>();
        readonly List<GameObject> _backs = new List<GameObject>();
        float _opponentHealthWidth, _humanHealthWidth;
        RectTransform _ghost;
        Image _heroRing;
        CanvasGroup _handGroup;
        int _ghostSlots;
        float _handStep;
        int _peek = -1, _unpeeked = -1;
        bool _resultPlayed;
        readonly Dictionary<int, (CardDef def, Sprite art)> _left = new Dictionary<int, (CardDef, Sprite)>();  // for the log
        bool _floated;  // a number floated up since PlayResult began
        const float FloatTime = 0.9f;  // PlayOut already played the action's result: the render only lays out
        readonly Dictionary<int, (CardDef def, Vector3 at)> _departed = new Dictionary<int, (CardDef, Vector3)>();  // opponent units defeated this action

        void Awake()
        {
            Ui.Theme = Theme;
            _opponentHealthWidth = OpponentHealthFill.sizeDelta.x;
            _humanHealthWidth = HumanHealthFill.sizeDelta.x;
            _heroRing = OpponentHero.Find("TargetRing").GetComponent<Image>();
            CardBackTemplate.SetActive(false);
            _handGroup = Hand.gameObject.AddComponent<CanvasGroup>();

            TopLayer = Ui.Stretch("Top", Root, 0, 0, 0, 0);
            TopLayer.SetSiblingIndex(MessageText.transform.parent.GetSiblingIndex());

            _ghost = Ui.Node("Ghost", HumanUnits);
            _ghost.sizeDelta = new Vector2(CardView.Width * FieldScale, CardView.Height * FieldScale);
            Ui.Rounded(_ghost, Color.white.WithAlpha(0.28f), 12);
            _ghost.gameObject.SetActive(false);


            ShowMessage(UiText.Connecting);
        }

        // --- rendering

        /// <summary>
        /// Shows <paramref name="s"/>. With <paramref name="animate"/>, cards move to their new places
        /// and the result of <paramref name="action"/> (the last action) is played out first.
        /// </summary>
        public void Render(GameState s, IReadOnlyDictionary<string, CardDef> defs, string opponentName, bool animate,
            GameAction action = null)
        {
            var previous = State;
            Defs = defs;
            if (animate && previous != null && action?.result != null && !_resultPlayed)
            {
                _spawnAt.Clear();
                PlayResult(action, action.result, previous.human_seat);
            }
            _resultPlayed = false;
            State = s;
            Defs = defs;
            OpponentName = opponentName;
            animate &= previous != null;
            var human = s.Human;
            var opponent = s.Opponent;
            var playable = new HashSet<int>();
            foreach (var a in s.legal_actions)
                if (a.type == ActionTypes.Play && a.card.HasValue) playable.Add(a.card.Value);

            var seen = new HashSet<int>();
            LayoutRow(OpponentUnits, opponent.play, "opponent_play", seen, animate, 0);
            LayoutRow(HumanUnits, human.play, "human_play", seen, animate, _ghostSlots);
            LayoutHand(human.hand ?? new List<CardInstance>(), playable, seen, animate);
            RemoveCardsNotIn(seen, animate);
            LayoutBacks(opponent.hand_count);
            _handGroup.alpha = s.InMulligan ? 0f : 1f;
            _handGroup.blocksRaycasts = !s.InMulligan;

            OpponentNameText.text = opponentName;
            OpponentInfoText.text = $"{DeckLabel(opponent)}\n{UiText.Deck} {opponent.deck_count}\n{UiText.Hand} {opponent.hand_count}";
            SetHealth(OpponentHealthFill, _opponentHealthWidth, OpponentHealthText, opponent.health, animate);
            SetCrystals(OpponentCrystals, OpponentManaText, opponent);

            HumanNameText.text = UiText.You;
            HumanInfoText.text = $"{DeckLabel(human)}\n{UiText.Deck} {human.deck_count}";
            SetHealth(HumanHealthFill, _humanHealthWidth, HumanHealthText, human.health, animate);
            SetCrystals(HumanCrystals, HumanManaText, human);
            TurnText.text = $"{UiText.Turn} {s.turn}";

            var spore = Commands.Find(s, a => a.type == ActionTypes.SpareSpore);
            SpareSporeButton.gameObject.SetActive(spore != null);
            if (spore != null) SpareSporeLabel.text = spore.text.ToUpperInvariant();
            SetHeroTarget(false, false);
        }

        /// <summary>The player's deck, e.g. "Moss · best deck", its class's name in the class colour.</summary>
        static string DeckLabel(PlayerState p)
        {
            if (p.deck_kind == "mixed") return UiText.MixedDeckLabel;
            string name = p.aspect != null && CardText.Aspects.TryGetValue(p.aspect, out var info) ? info.name
                : CardText.Aspects.TryGetValue("neutral", out var neutral) ? neutral.name : p.aspect;
            if (string.IsNullOrEmpty(name)) return "";
            var colour = ColorUtility.ToHtmlStringRGB(Palette.Aspect(Palette.AspectNumber(p.aspect)));
            return string.Format(p.deck_kind == "best" ? UiText.BestDeckLabel : UiText.ClassDeckLabel,
                $"<color=#{colour}>{name}</color>");
        }

        /// <summary>Re-lays out the current state, e.g. to snap a dropped card back.</summary>
        public void Relayout()
        {
            if (State != null) Render(State, Defs, OpponentName, true);
        }

        public CardView CardByUid(int uid) => _cards.TryGetValue(uid, out var v) ? v : null;

        /// <summary>A card's definition and art, on the board or taken off it by the last action's result.</summary>
        public (CardDef def, Sprite art) Lookup(int uid)
        {
            var view = CardByUid(uid);
            if (view != null) return (view.Def, view.Art.sprite);
            return _left.TryGetValue(uid, out var gone) ? gone : (null, null);
        }

        public bool IsInHumanHand(int uid) => Zone(uid) == "hand";
        public bool IsHumanUnit(int uid) => Zone(uid) == "human_play";
        public bool IsOpponentUnit(int uid) => Zone(uid) == "opponent_play";
        string Zone(int uid) => _zoneOf.TryGetValue(uid, out var z) ? z : null;

        public IEnumerable<CardView> OpponentUnitViews()
        {
            if (State == null) yield break;
            foreach (var c in State.Opponent.play)
                if (_cards.TryGetValue(c.uid, out var v)) yield return v;
        }

        /// <summary>A point in TopLayer space for a world position.</summary>
        public Vector2 ToTop(Vector3 world) => TopLayer.InverseTransformPoint(world);

        /// <summary>END TURN keeps its label; it only greys out while it isn't yours to press.</summary>
        public void SetEndTurnButton(bool interactable)
        {
            EndTurnLabel.text = UiText.EndTurn;
            EndTurnButton.interactable = interactable;
        }

        /// <summary>Pulses a glow behind END TURN: nothing else is left to do this turn.</summary>
        public void SetEndTurnGlow(bool on)
        {
            if (on == EndTurnGlow.gameObject.activeSelf) return;
            EndTurnGlow.DOKill();
            EndTurnGlow.gameObject.SetActive(on);
            if (!on) return;
            EndTurnGlow.color = Palette.Lantern.WithAlpha(0.35f);
            EndTurnGlow.DOFade(0.95f, 0.7f).SetEase(Ease.InOutSine).SetLoops(-1, LoopType.Yoyo);
        }

        /// <summary>A short notice over everything, e.g. why a card can't be played; it fades by itself.</summary>
        public void Toast(string text)
        {
            var rt = Ui.Node("Toast", Root);
            Ui.Anchor(rt, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0f, 60f), new Vector2(0f, 44f));
            Ui.Pill(rt, text, Palette.Glass, 18, display: false);
            rt.SetAsLastSibling();
            var group = rt.gameObject.AddComponent<CanvasGroup>();
            group.blocksRaycasts = false;
            var seq = DOTween.Sequence();
            seq.Append(rt.DOPunchScale(Vector3.one * 0.08f, 0.3f, 6));
            seq.AppendInterval(1.8f);
            seq.Append(group.DOFade(0f, 0.4f));
            seq.OnComplete(() => Destroy(rt.gameObject));
        }

        /// <summary>A one-line notice (server errors, connection problems); null or empty hides it.</summary>
        public void ShowMessage(string text)
        {
            var box = MessageText.transform.parent;
            MessageText.text = text ?? "";
            box.gameObject.SetActive(!string.IsNullOrEmpty(text));
            if (!string.IsNullOrEmpty(text)) box.SetAsLastSibling();
        }

        // --- drag previews

        /// <summary>A light slot at the end of your row where a played card will land.</summary>
        public void ShowGhostSlot(bool show)
        {
            int slots = show ? 1 : 0;
            if (slots == _ghostSlots || State == null) return;
            _ghostSlots = slots;
            _ghost.gameObject.SetActive(show);
            LayoutRow(HumanUnits, State.Human.play, "human_play", new HashSet<int>(), true, _ghostSlots);
        }

        /// <summary>Outlines the full crystals a play would spend; 0 clears it.</summary>
        public void PreviewManaSpend(int spend)
        {
            var p = State.Human;
            for (int i = 0; i < HumanCrystals.childCount; i++)
            {
                var gem = HumanCrystals.GetChild(i);
                bool spent = i < spend && i < p.mana;
                gem.GetChild(0).gameObject.SetActive(spent);
                gem.GetChild(1).localScale = Vector3.one * (spent ? 1.1f : 1f);
            }
            HumanManaText.text = spend > 0 ? $"{p.mana} → {p.mana - spend}" : $"{p.mana}/{p.crystals}";
        }

        /// <summary>
        /// The enemy hero as an attack target: a faint ring while it's an option, a bright one under
        /// the finger with the health it would have left.
        /// </summary>
        public void SetHeroTarget(bool option, bool hovered, int damage = 0)
        {
            _heroRing.gameObject.SetActive(option);
            _heroRing.color = hovered ? Palette.GlowTarget : Palette.GlowTarget.WithAlpha(0.45f);
            int health = Mathf.Max(State?.Opponent.health ?? 0, 0);
            // The heart shows the health it would have left, in gold, while an attack on it is under the finger.
            bool preview = hovered && damage > 0;
            OpponentHealthText.text = (preview ? Mathf.Max(health - damage, 0) : health).ToString();
            OpponentHealthText.color = preview ? Palette.Firefly : Color.white;
        }

        // --- the opponent's actions

        /// <summary>What happens before the state changes: the arrow of an attack, on a unit or your hero.</summary>
        public IEnumerator ShowAction(GameAction action, ArrowView arrow)
        {
            var actor = action.card.HasValue ? CardByUid(action.card.Value) : null;
            if (actor == null || (action.type != ActionTypes.Attack && action.type != ActionTypes.AttackHero)) yield break;
            var target = action.type == ActionTypes.Attack && action.target.HasValue ? CardByUid(action.target.Value) : null;
            if (action.type == ActionTypes.Attack && target == null) yield break;
            // The AI attacks your units or your hero (the panel bottom left).
            Vector3 at = target != null ? target.Rect.position : HumanHealthText.transform.position;
            actor.SetMark(CardMark.Selected);
            target?.SetTargetRing(TargetRing.Hovered);
            arrow.Show(ToTop(actor.Rect.position), ToTop(at), Palette.GlowTarget, true);
            yield return new WaitForSeconds(0.55f);
            arrow.Hide();
            actor.SetMark(CardMark.None);
            target?.SetTargetRing(TargetRing.None);
        }

        /// <summary>
        /// An attack, either side's, before the state changes: the attacker lines up with its target
        /// (below it from your row, above it from theirs), draws back, then bashes into it. The
        /// result and the new layout follow, so a survivor slides home and a defeated one dies where it hit.
        /// </summary>
        public IEnumerator Bash(GameAction action)
        {
            if (action == null || !action.card.HasValue ||
                (action.type != ActionTypes.Attack && action.type != ActionTypes.AttackHero)) yield break;
            var actor = CardByUid(action.card.Value);
            if (actor == null) yield break;
            bool fromBelow = IsHumanUnit(actor.Uid);
            var target = action.type == ActionTypes.AttackHero ? (fromBelow ? OpponentHero : HumanHero)
                : action.target.HasValue ? CardByUid(action.target.Value)?.Rect : null;
            if (target == null) yield break;

            var rt = actor.Rect;
            rt.DOKill();
            actor.SetMark(CardMark.None);
            rt.SetParent(TopLayer, true);  // over both rows; the next layout puts it back
            float unit = Root.lossyScale.y;
            float reach = (rt.rect.height * rt.lossyScale.y + target.rect.height * target.lossyScale.y) / 2f;
            var side = fromBelow ? Vector3.down : Vector3.up;
            var centre = target.TransformPoint(target.rect.center);  // hero panels pivot on a corner
            var face = centre + side * (reach + BashGap * unit);
            var hit = centre + side * (reach - BashOverlap * unit);

            var seq = DOTween.Sequence();
            seq.Append(rt.DOMove(face, 0.3f).SetEase(Ease.OutCubic));
            seq.Join(rt.DOScale(rt.localScale * 1.08f, 0.3f).SetEase(Ease.OutCubic));
            seq.Join(rt.DOLocalRotateQuaternion(Quaternion.identity, 0.3f));
            seq.Append(rt.DOMove(face + side * 16f * unit, 0.12f).SetEase(Ease.OutQuad));
            seq.Append(rt.DOMove(hit, 0.09f).SetEase(Ease.InQuad));
            yield return seq.WaitForCompletion();
        }

        /// <summary>How long the last part of a result takes to play out: what to wait for before the game over screen.</summary>
        public float ResultTime { get; private set; }

        /// <summary>How long a new layout takes to slide cards into place.</summary>
        public float LayoutTime => Move;

        /// <summary>
        /// Plays out what <paramref name="action"/> did, before the new state is laid out. The
        /// opponent's played card is read large first. Then the result's stages, in order: what the
        /// action itself did (an attack's damage and defeats), then each ability's part. Before each
        /// ability's part the last one's animations finish, and an ability of the opponent's is read
        /// large (the card itself, or a copy where it was defeated), so a trigger shows after what set it off.
        /// Reading holds for <paramref name="hold"/> seconds, or until a tap.
        /// </summary>
        public IEnumerator PlayOut(GameAction action, float hold)
        {
            var r = action?.result;
            ResultTime = 0f;
            if (r == null || State == null) yield break;
            _spawnAt.Clear();
            _departed.Clear();
            _left.Clear();
            var shown = new List<int>();
            if (action.type == ActionTypes.Play && action.card.HasValue && action.player != State.human_seat)
                foreach (var m in r.moves)
                    if (m.uid == action.card && m.card_id != null && Defs.TryGetValue(m.card_id, out var def))
                    {
                        // From their hidden hand: this is the card from now on. A unit flies on to its
                        // place in the next layout; an action card resolves from the middle.
                        var played = ShowOutside(def, OpponentBacks.position);
                        played.SetUid(m.uid.Value);
                        played.Input.Handler = InputHandler;
                        _cards[m.uid.Value] = played;
                        shown.Add(m.uid.Value);
                        yield return Enlarge(played, string.Format(UiText.OpponentPlays, OpponentName), hold, false);
                        break;
                    }
            // An older server sends no stages: the whole result is one, with every ability read first.
            var stages = r.stages != null && r.stages.Count > 0 ? r.stages : null;
            if (stages == null)
            {
                foreach (int uid in r.abilities) yield return ReadAbility(uid, hold, shown);
                stages = new List<ActionResult> { r };
            }
            for (int i = 0; i < stages.Count; i++)
            {
                if (i > 0 && stages[i].abilities.Count > 0)
                {
                    if (ResultTime > 0f) yield return new WaitForSeconds(ResultTime);
                    yield return ReadAbility(stages[i].abilities[0], hold, shown);
                }
                ResultTime = PlayResult(action, stages[i], State.human_seat);
            }
            _resultPlayed = true;
        }

        /// <summary>Reads an opponent's ability large: their unit on the board, or a copy where it was just defeated.</summary>
        IEnumerator ReadAbility(int uid, float hold, List<int> shown)
        {
            if (shown.Contains(uid)) yield break;
            string caption = string.Format(UiText.OpponentAbility, OpponentName);
            var view = CardByUid(uid);
            if (view != null && IsOpponentUnit(uid) && view.Def != null)
            {
                shown.Add(uid);
                yield return Enlarge(view, caption, hold, true);
            }
            else if (view == null && _departed.TryGetValue(uid, out var gone))
            {
                shown.Add(uid);
                var copy = ShowOutside(gone.def, gone.at);
                yield return Enlarge(copy, caption, hold, false);
                if (copy != null) Resolved(copy).OnComplete(() => Destroy(copy.gameObject));
            }
        }

        /// <summary>
        /// Lifts <paramref name="card"/> over a dimmed board, large in the middle with a caption, until a
        /// tap or <paramref name="hold"/> seconds; then, with <paramref name="goBack"/>, back to its place.
        /// </summary>
        IEnumerator Enlarge(CardView card, string caption, float hold, bool goBack)
        {
            var root = Ui.Stretch("Spotlight", TopLayer, 0, 0, 0, 0);
            var group = root.gameObject.AddComponent<CanvasGroup>();
            Ui.Scrim(root, "Scrim", 0.5f);  // catches the tap, so it doesn't land on the board
            float half = CardView.Height * SpotlightScale / 2f;
            Ui.Display(At(root, half + 34f), caption, 24);
            Ui.Body(At(root, -half - 22f), UiText.TapToContinue, 14, Palette.SubtleText, TextAlignmentOptions.Center);
            group.alpha = 0f;
            group.DOFade(1f, 0.15f);

            var home = card.transform.parent;
            int sibling = card.transform.GetSiblingIndex();
            var from = card.Rect.position;
            var scale = card.Rect.localScale;
            var rotation = card.Rect.localRotation;
            bool blocks = card.Group.blocksRaycasts;
            var rt = card.Rect;
            rt.DOKill();
            rt.SetParent(root, true);  // above the scrim
            card.Group.blocksRaycasts = false;
            var middle = root.TransformPoint(root.rect.center + new Vector2(0f, 10f));
            rt.DOMove(middle, 0.3f).SetEase(Ease.OutCubic);
            rt.DOScale(SpotlightScale, 0.3f).SetEase(Ease.OutBack);
            rt.DOLocalRotateQuaternion(Quaternion.identity, 0.3f);

            yield return WaitOrTap(hold);
            group.DOFade(0f, 0.2f).OnComplete(() => Destroy(root.gameObject));
            if (card == null) yield break;
            rt.DOKill();
            rt.SetParent(home, true);
            card.Group.blocksRaycasts = blocks;
            if (!goBack) yield break;
            rt.SetSiblingIndex(sibling);
            rt.DOMove(from, 0.25f).SetEase(Ease.OutCubic);
            rt.DOScale(scale, 0.25f).SetEase(Ease.OutCubic);
            rt.DOLocalRotateQuaternion(rotation, 0.25f);
            yield return new WaitForSeconds(0.25f);
        }

        static RectTransform At(RectTransform parent, float y)
        {
            var rt = Ui.Node("Label", parent);
            Ui.Anchor(rt, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), new Vector2(0f, 10f + y), new Vector2(600, 36));
            return rt;
        }

        /// <summary>Waits <paramref name="seconds"/>, or less if the player taps or clicks anywhere.</summary>
        public static IEnumerator WaitOrTap(float seconds)
        {
            float end = Time.time + seconds;
            yield return null;  // not the tap that may have started this
            while (Time.time < end && !(Pointer.current?.press.wasPressedThisFrame ?? false))
                yield return null;
        }

        // --- layout

        CardView CardFor(CardInstance c, RectTransform parent)
        {
            if (!_cards.TryGetValue(c.uid, out var view))
            {
                view = Instantiate(CardPrefab, parent);
                view.name = $"Card {c.uid}";
                view.Input.Handler = InputHandler;
                _cards[c.uid] = view;
            }
            else if (view.transform.parent != parent)
            {
                view.transform.SetParent(parent, true);
            }
            if (Defs.TryGetValue(c.card_id, out var def)) view.Bind(def, c);
            else Debug.LogWarning($"Unknown card_id {c.card_id}");
            return view;
        }

        /// <summary>
        /// The HUD a row of units must stay clear of: the hero panels, buttons and the action log.
        /// Only the ones level with the row count, so a row can use the full width between them.
        /// </summary>
        IEnumerable<RectTransform> RowObstacles()
        {
            yield return OpponentHero;
            yield return HumanHero;
            yield return (RectTransform)EndTurnButton.transform;
            yield return (RectTransform)SpareSporeButton.transform;
            yield return (RectTransform)HelpButton.transform;
            if (LogStrip != null) yield return LogStrip;
        }

        /// <summary>The span (in <paramref name="row"/>'s x) a row of cards can take without covering the HUD.</summary>
        (float left, float right) FreeSpan(RectTransform row, float halfHeight)
        {
            var corners = new Vector3[4];
            var at = Root.InverseTransformPoint(row.position);
            float left = Root.rect.xMin + RowClearance, right = Root.rect.xMax - RowClearance;
            foreach (var o in RowObstacles())
            {
                if (o == null || !o.gameObject.activeInHierarchy) continue;
                o.GetWorldCorners(corners);
                Vector2 min = Root.InverseTransformPoint(corners[0]), max = Root.InverseTransformPoint(corners[2]);
                if (max.y < at.y - halfHeight || min.y > at.y + halfHeight) continue;
                if ((min.x + max.x) / 2f < at.x) left = Mathf.Max(left, max.x + RowClearance);
                else right = Mathf.Min(right, min.x - RowClearance);
            }
            return (left - at.x, right - at.x);
        }

        void LayoutRow(RectTransform row, List<CardInstance> units, string zone, HashSet<int> seen, bool animate, int extraSlots)
        {
            int n = units.Count + extraSlots;
            float slot = CardView.Width * FieldScale;
            // Full size wherever the row fits between the HUD: first its gaps close, then it moves
            // off centre (the enemy hero's panel only blocks the left), and only then do cards shrink.
            var (lo, hi) = FreeSpan(row, CardView.Height * FieldScale / 2f);
            float room = hi - lo;
            float gap = RowGap;
            if (n > 1 && n * slot + (n - 1) * gap > room) gap = Mathf.Max(MinRowGap, (room - n * slot) / (n - 1));
            float width = n * slot + (n - 1) * gap;
            float fit = width > room ? room / width : 1f;
            float centre = Mathf.Clamp(0f, lo + width * fit / 2f, Mathf.Max(lo + width * fit / 2f, hi - width * fit / 2f));
            for (int i = 0; i < units.Count; i++)
            {
                var c = units[i];
                bool known = _cards.ContainsKey(c.uid);
                var view = CardFor(c, row);
                seen.Add(c.uid);
                if (!known && animate && _spawnAt.TryGetValue(c.uid, out var from))
                {
                    view.Rect.position = from;  // e.g. played from the opponent's hand
                    view.Rect.localScale = Vector3.one * 0.4f;
                }
                var pos = new Vector2(centre + (i - (n - 1) / 2f) * (slot + gap) * fit, 0f);
                bool arriving = Zone(c.uid) != zone;
                Place(view, pos, Vector3.one * FieldScale * fit, Quaternion.identity, animate);
                view.SetInPlay(true, arriving && animate ? Move : 0f);  // a Guard frame lands after the unit does
                view.Rect.SetSiblingIndex(i);
                // Your units that can still do something glow, like playable cards in your hand.
                bool ready = zone == "human_play" && (HasAction(c.uid, ActionTypes.Attack) ||
                    HasAction(c.uid, ActionTypes.AttackHero));
                view.SetMark(ready ? CardMark.Playable : CardMark.None);
                _zoneOf[c.uid] = zone;
            }
            if (extraSlots > 0)
            {
                _ghost.anchoredPosition = new Vector2(centre + (n - 1) / 2f * (slot + gap) * fit, 0f);
                _ghost.localScale = Vector3.one * fit;
            }
        }

        void LayoutHand(List<CardInstance> hand, HashSet<int> playable, HashSet<int> seen, bool animate)
        {
            int n = hand.Count;
            _handStep = n > 1 ? Mathf.Min(HandStep, (HandMaxWidth - CardView.Width) / (n - 1)) : 0f;
            if (!hand.Exists(c => c.uid == _peek)) _peek = -1;
            for (int i = 0; i < n; i++)
            {
                var c = hand[i];
                bool known = _cards.ContainsKey(c.uid);
                var view = CardFor(c, Hand);
                seen.Add(c.uid);
                if (!known && animate && _spawnAt.TryGetValue(c.uid, out var from))
                    view.Rect.position = from;  // drawn: in from your deck
                PlaceInHand(view, i, n, animate);
                view.SetInPlay(false);
                view.SetMark(playable.Contains(c.uid) ? CardMark.Playable
                    : c.unusable != null ? CardMark.Unusable : CardMark.None);
                _zoneOf[c.uid] = "hand";
            }
            if (_peek >= 0) CardByUid(_peek)?.Rect.SetAsLastSibling();  // the later cards' places moved it down
        }

        /// <summary>
        /// Puts hand card <paramref name="i"/> of <paramref name="n"/> in the fan, or, if it's the one
        /// being peeked at, straight and large above its slot, on top of the others.
        /// </summary>
        void PlaceInHand(CardView view, int i, int n, bool animate)
        {
            // The fan pivots each card on its bottom centre, which sits on a shallow arc; the
            // arc follows x so a big, tightly packed hand doesn't curl off the screen.
            float x = (i - (n - 1) / 2f) * _handStep;
            if (view.Uid == _peek)
            {
                float edge = Root.rect.width / 2f - CardView.Width * PeekScale / 2f - 8f;
                var at = new Vector2(Mathf.Clamp(x, -edge, edge), PeekBottom + CardView.Height * PeekScale / 2f);
                Place(view, at, Vector3.one * PeekScale, Quaternion.identity, animate, PeekMove);
                view.Rect.SetAsLastSibling();
                return;
            }
            float u = x / HandStep;
            float angle = -u * 4f;
            var bottom = new Vector2(x, -26f - u * u * 6f);
            float rad = angle * Mathf.Deg2Rad;
            var centre = bottom + new Vector2(-Mathf.Sin(rad), Mathf.Cos(rad)) * (CardView.Height / 2f);
            Place(view, centre, Vector3.one, Quaternion.Euler(0f, 0f, angle), animate, view.Uid == _unpeeked ? PeekMove : Move);
            view.Rect.SetSiblingIndex(i);
        }

        /// <summary>The hand card being read large (mouse over it, or a finger held on it); -1 for none.</summary>
        public int Peeked => _peek;

        /// <summary>Shows hand card <paramref name="uid"/> large above its slot (-1: none), and puts the last one back.</summary>
        public void SetPeek(int uid)
        {
            if (uid == _peek || State?.Human.hand == null) return;
            int old = _peek;
            _peek = uid;
            var hand = State.Human.hand;
            foreach (int changed in new[] { old, uid })
            {
                int i = hand.FindIndex(c => c.uid == changed);
                var view = CardByUid(changed);
                // A card being dragged has left the hand's transform: the drag owns it.
                if (i < 0 || view == null || view.transform.parent != Hand) continue;
                _unpeeked = changed == old ? old : -1;
                PlaceInHand(view, i, hand.Count, true);
                // Back in the fan, the cards after it still go on top.
                if (changed == old)
                    for (int j = i + 1; j < hand.Count; j++) CardByUid(hand[j].uid)?.Rect.SetSiblingIndex(j);
            }
            _unpeeked = -1;
            if (_peek >= 0) CardByUid(_peek)?.Rect.SetAsLastSibling();
        }

        /// <summary>
        /// The hand card whose slot is under <paramref name="screen"/>, by its place in the fan rather
        /// than the cards' current shapes, so a large peeked card doesn't hide its neighbours' slots.
        /// <paramref name="anyHeight"/>: only the x counts (a finger sliding along the hand). -1 if none.
        /// </summary>
        public int HandCardAt(Vector2 screen, Camera cam, bool anyHeight)
        {
            var hand = State?.Human.hand;
            if (hand == null || hand.Count == 0) return -1;
            RectTransformUtility.ScreenPointToLocalPointInRectangle(Hand, screen, cam, out var p);
            int n = hand.Count;
            float half = (n - 1) / 2f * _handStep + CardView.Width / 2f;
            if (!anyHeight && (p.y < -40f || p.y > CardView.Height - 30f || Mathf.Abs(p.x) > half)) return -1;
            int i = _handStep > 0f ? Mathf.RoundToInt(p.x / _handStep + (n - 1) / 2f) : 0;
            return hand[Mathf.Clamp(i, 0, n - 1)].uid;
        }

        static void Place(CardView view, Vector2 pos, Vector3 scale, Quaternion rotation, bool animate, float time = Move)
        {
            var rt = view.Rect;
            rt.DOKill();
            view.SetDimmed(false);
            view.SetTargetRing(TargetRing.None);
            view.SetBadge(null, Color.clear);
            if (!animate)
            {
                rt.anchoredPosition = pos;
                rt.localScale = scale;
                rt.localRotation = rotation;
                return;
            }
            rt.DOAnchorPos(pos, time).SetEase(Ease.OutCubic);
            rt.DOScale(scale, time).SetEase(Ease.OutCubic);
            rt.DOLocalRotateQuaternion(rotation, time).SetEase(Ease.OutCubic);
        }

        bool HasAction(int uid, string type)
        {
            foreach (var a in State.legal_actions)
                if (a.card == uid && a.type == type) return true;
            return false;
        }

        /// <summary>
        /// Plays out an action's result before the new layout: damage and defeats on the cards
        /// involved, hero damage and healing, and cards moving to the discard pile or from a deck
        /// or hidden hand.
        /// </summary>
        /// <returns>How long its animations take, in seconds.</returns>
        float PlayResult(GameAction action, ActionResult r, int humanSeat)
        {
            float time = 0f;
            void Takes(float seconds) => time = Mathf.Max(time, seconds);
            _floated = false;
            // Which card did what: pulse each ability's source in order.
            for (int i = 0; i < r.abilities.Count; i++)
            {
                var source = CardByUid(r.abilities[i]);
                if (source == null) continue;
                DOVirtual.DelayedCall(i * 0.3f, () => { if (source) source.Pulse(); });
                Takes(i * 0.3f + 0.45f);
            }
            foreach (var d in r.damage)
            {
                var view = CardByUid(d.uid);
                if (view == null || d.amount <= 0) continue;
                FloatText(view.Rect.position, $"−{d.amount}", Palette.Health);
                view.Visual.DOShakeAnchorPos(0.35f, 8f, 20);
            }
            foreach (var h in r.healed)
            {
                var view = CardByUid(h.uid);
                if (view != null) FloatText(view.HealthText.transform.position, $"+{h.amount}", Palette.StatUp);
            }
            foreach (var e in r.effects)
            {
                var view = CardByUid(e.uid);
                if (view != null) FloatEffect(view, e);
            }
            foreach (var p in r.hero_damage)
            {
                if (p.amount <= 0) continue;
                var health = p.player == humanSeat ? HumanHealthText : OpponentHealthText;
                FloatText(health.transform.position, $"−{p.amount}", Palette.Health);
                (p.player == humanSeat ? HumanHero : OpponentHero).DOShakeAnchorPos(0.35f, 8f, 20);
            }
            foreach (var p in r.hero_healed)
                if (p.amount > 0)
                    FloatText((p.player == humanSeat ? HumanHealthText : OpponentHealthText).transform.position,
                        $"+{p.amount}", Palette.StatUp);
            foreach (var p in r.crystals)
                if (p.amount > 0)
                    FloatText((p.player == humanSeat ? HumanManaText : OpponentManaText).transform.position,
                        $"+{p.amount}", Palette.Energy);
            foreach (var m in r.moves)
            {
                bool human = m.player == humanSeat;
                var view = m.uid.HasValue ? CardByUid(m.uid.Value) : null;
                bool played = action.type == ActionTypes.Play && m.uid == action.card;
                if (m.to == Zones.Discard)
                {
                    // An action card resolving, a unit defeated, or a card discarded from a hand.
                    if (view == null && m.card_id != null && Defs.TryGetValue(m.card_id, out var def))
                        view = ShowOutside(def, OpponentBacks.position);
                    if (view == null) continue;
                    if (played) Takes(Leave(view, human ? ShowPlayed : Resolved));  // theirs was just read large
                    else if (m.from == Zones.Play) Takes(Leave(view, Defeat));
                    else Takes(Leave(view, Discarded));
                }
                else if (m.from == Zones.Play && m.to == Zones.Hand && !human && view != null)
                {
                    Takes(Leave(view, v => FlyInto(v, OpponentBacks)));  // returned to a hidden hand
                }
                else if (m.from == Zones.Hand && m.to == Zones.Play && !human && m.uid.HasValue)
                {
                    _spawnAt[m.uid.Value] = OpponentBacks.position;
                }
                else if (m.from == Zones.Deck && m.to == Zones.Hand && human && m.uid.HasValue)
                {
                    _spawnAt[m.uid.Value] = HumanInfoText.transform.position;  // your deck count
                }
            }
            if (_floated) Takes(FloatTime);
            return time;
        }

        /// <summary>A card the board doesn't hold (the opponent's action or discard), shown from <paramref name="from"/>.</summary>
        CardView ShowOutside(CardDef def, Vector3 from)
        {
            var view = Instantiate(CardPrefab, TopLayer);
            view.Bind(def, null);
            view.Rect.position = from;
            view.Rect.localScale = Vector3.one * 0.4f;
            view.Input.Handler = null;
            return view;
        }

        /// <summary>An action card: shown large in the middle while it resolves, then off to the discard pile.</summary>
        Sequence ShowPlayed(CardView view)
        {
            var seq = DOTween.Sequence();
            seq.Append(view.Rect.DOAnchorPos(new Vector2(0f, 40f), 0.3f).SetEase(Ease.OutCubic));
            seq.Join(view.Rect.DOScale(1.25f, 0.3f));
            seq.Join(view.Rect.DOLocalRotateQuaternion(Quaternion.identity, 0.3f));
            seq.AppendInterval(0.7f);
            seq.Append(view.Group.DOFade(0f, 0.3f));
            seq.Join(view.Rect.DOScale(0.6f, 0.3f));
            return seq;
        }

        /// <summary>The opponent's action card, already read large in the middle, fades as it resolves.</summary>
        static Sequence Resolved(CardView view)
        {
            var seq = DOTween.Sequence();
            seq.Append(view.Group.DOFade(0f, 0.35f));
            seq.Join(view.Rect.DOScale(view.Rect.localScale * 0.8f, 0.35f));
            return seq;
        }

        static Sequence Discarded(CardView view)
        {
            var seq = DOTween.Sequence();
            seq.Append(view.Rect.DOAnchorPos(view.Rect.anchoredPosition + new Vector2(0f, -60f), 0.4f));
            seq.Join(view.Group.DOFade(0f, 0.4f));
            return seq;
        }

        void FloatEffect(CardView view, EffectRecord e)
        {
            string sign = e.value >= 0 ? "+" : "−";
            switch (e.kind)
            {
                case "stat":
                    var at = e.stat == "power" ? view.PowerText.transform : e.stat == "health" ? view.HealthText.transform : view.Rect;
                    FloatText(at.position, $"{sign}{Mathf.Abs(e.value)}", e.value >= 0 ? Palette.StatUp : Palette.StatDown);
                    break;
                case "keyword":
                    FloatText(view.Rect.position, CardText.KeywordLabel(e.keyword, e.value), Palette.StatUp);
                    break;
                case "freeze":
                    FloatText(view.Rect.position, UiText.Frozen, Palette.Hex("#BDEBFF"));
                    break;
            }
        }

        /// <summary>Takes a card off the board (it's no longer in any zone the board shows) and animates it out.</summary>
        /// <returns>How long its animation takes.</returns>
        float Leave(CardView view, System.Func<CardView, Sequence> animation)
        {
            if (Zone(view.Uid) == "opponent_play" && view.Def != null) _departed[view.Uid] = (view.Def, view.Rect.position);
            if (view.Uid >= 0) _left[view.Uid] = (view.Def, view.Art.sprite);
            _cards.Remove(view.Uid);
            _zoneOf.Remove(view.Uid);
            view.Input.Handler = null;
            view.Rect.DOKill();
            view.transform.SetParent(TopLayer, true);
            var seq = animation(view).OnComplete(() => Destroy(view.gameObject));
            return seq.Duration();
        }

        static Sequence FlyInto(CardView view, RectTransform target)
        {
            var seq = DOTween.Sequence();
            seq.Append(view.Rect.DOMove(target.position, 0.4f).SetEase(Ease.InCubic));
            seq.Join(view.Rect.DOScale(0.15f, 0.4f).SetEase(Ease.InCubic));
            return seq;
        }

        Sequence Defeat(CardView view)
        {
            FloatText(view.Rect.position + Vector3.up * 30f * Root.lossyScale.y, UiText.Defeated, Palette.Health);
            var seq = DOTween.Sequence();
            seq.Append(view.Visual.DOShakeAnchorPos(0.3f, 10f, 24));
            seq.Append(view.Group.DOFade(0f, 0.35f));
            seq.Join(view.Rect.DOScale(view.Rect.localScale * 0.8f, 0.35f));
            return seq;
        }

        /// <summary>Anything else that left the board (e.g. a mulligan put-back) fades out quietly.</summary>
        void RemoveCardsNotIn(HashSet<int> seen, bool animate)
        {
            var gone = new List<int>();
            foreach (var kv in _cards)
                if (!seen.Contains(kv.Key)) gone.Add(kv.Key);
            foreach (int uid in gone)
            {
                var view = _cards[uid];
                if (!animate)
                {
                    _cards.Remove(uid);
                    _zoneOf.Remove(uid);
                    Destroy(view.gameObject);
                    continue;
                }
                Leave(view, v =>
                {
                    var seq = DOTween.Sequence();
                    seq.Append(v.Group.DOFade(0f, 0.3f));
                    return seq;
                });
            }
        }

        void LayoutBacks(int count)
        {
            while (_backs.Count < count)
            {
                var back = Instantiate(CardBackTemplate, OpponentBacks);
                back.SetActive(true);
                _backs.Add(back);
            }
            // Your hand's fan, mirrored: each back hangs from its top centre on a shallow arc above the screen.
            float step = count > 1 ? Mathf.Min(HandStep, (BackMaxWidth - CardView.Width) / (count - 1)) : 0f;
            for (int i = 0; i < _backs.Count; i++)
            {
                bool shown = i < count;
                _backs[i].SetActive(shown);
                if (!shown) continue;
                float x = (i - (count - 1) / 2f) * step;
                float u = x / HandStep;
                float angle = u * 4f;
                var top = new Vector2(x, CardView.Height - BackVisible + u * u * 6f);
                float rad = angle * Mathf.Deg2Rad;
                var rt = (RectTransform)_backs[i].transform;
                rt.anchoredPosition = top + new Vector2(Mathf.Sin(rad), -Mathf.Cos(rad)) * (CardView.Height / 2f);
                rt.localRotation = Quaternion.Euler(0f, 0f, angle);
            }
        }

        // --- effects

        void FlyCardBack(RectTransform from, RectTransform to)
        {
            var back = Instantiate(CardBackTemplate, TopLayer);
            back.SetActive(true);
            var rt = (RectTransform)back.transform;
            rt.position = from.position;
            var seq = DOTween.Sequence();
            seq.Append(rt.DOMove(to.position, 0.45f).SetEase(Ease.InOutCubic));
            seq.Join(rt.DOScale(0.3f, 0.45f).SetEase(Ease.InCubic));
            seq.OnComplete(() => Destroy(back));
        }

        void FloatText(Vector3 world, string text, Color colour)
        {
            _floated = true;
            var rt = Ui.Node("Float", TopLayer);
            rt.sizeDelta = new Vector2(200, 40);
            rt.position = world;
            var label = Ui.Number(rt, text, 26);
            label.color = colour;
            var seq = DOTween.Sequence();
            seq.Append(rt.DOAnchorPosY(rt.anchoredPosition.y + 50f, 0.9f).SetEase(Ease.OutCubic));
            seq.Insert(0.5f, DOTween.To(() => label.alpha, x => label.alpha = x, 0f, 0.4f));  // TMP tweens are DOTween Pro only
            seq.OnComplete(() => Destroy(rt.gameObject));
        }

        // --- HUD

        void SetHealth(RectTransform fill, float fullWidth, TMP_Text label, int health, bool animate)
        {
            health = Mathf.Max(health, 0);  // never shown below 0, whatever the server sends
            float t = Mathf.Clamp01(health / (float)HeroHealth);
            var size = new Vector2(fullWidth * t, fill.sizeDelta.y);
            fill.DOKill();
            fill.gameObject.SetActive(t > 0f);
            if (animate) fill.DOSizeDelta(size, 0.5f).SetEase(Ease.OutCubic);
            else fill.sizeDelta = size;
            label.text = health.ToString();
        }

        /// <summary>One crystal per mana crystal: full ones lit, spent ones empty; "mana/crystals" beside them.</summary>
        void SetCrystals(RectTransform crystals, TMP_Text label, PlayerState p)
        {
            var template = crystals.GetChild(0).gameObject;
            while (crystals.childCount < p.crystals)
                Instantiate(template, crystals);
            for (int i = 0; i < crystals.childCount; i++)
            {
                var gem = crystals.GetChild(i);
                gem.gameObject.SetActive(i < p.crystals);
                gem.GetChild(0).gameObject.SetActive(false);
                var crystal = gem.GetChild(1);
                crystal.GetComponent<Image>().sprite = i < p.mana ? ManaFull : ManaEmpty;
                crystal.localScale = Vector3.one;
            }
            label.text = $"{p.mana}/{p.crystals}";
        }
    }
}
