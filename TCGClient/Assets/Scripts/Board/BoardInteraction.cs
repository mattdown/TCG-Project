using System;
using System.Collections.Generic;
using DG.Tweening;
using Newtonsoft.Json.Linq;
using Tcg.Protocol;
using Tcg.View;
using TMPro;
using UnityEngine;
using UnityEngine.EventSystems;
using UnityEngine.InputSystem;
using UnityEngine.UI;

namespace Tcg.Board
{
    /// <summary>
    /// Drag to act, tap to inspect (docs/client-design.md, "Interaction"). Every drop zone comes
    /// from the state's legal_actions: a zone lights up only if a matching action exists, and a
    /// drop sends that action's index. Previews come from the server's action previews.
    /// Hand cards show large to read: under the mouse, or on a touch screen while a finger holds
    /// one; sliding the finger along the hand reads each card in turn, and moving it up plays the
    /// one showing.
    /// </summary>
    public class BoardInteraction : MonoBehaviour, ICardInputHandler
    {
        public BoardView Board;

        /// <summary>The human decided something: send it to the server.</summary>
        public event Action<IGameCommand> CommandIssued;
        public event Action NewGameRequested;
        /// <summary>The dev panel's START: a scenario and an optional seed.</summary>
        public event Action<JObject, int?> ScenarioRequested;

        /// <summary>True while the human may act: their decision and no request in flight.</summary>
        public bool Interactive { get; set; }
        public ArrowView Arrow { get; private set; }

        /// <summary>The cards picked to put back during the mulligan, in hand order.</summary>
        public IReadOnlyList<int> MulliganSelection => _mulligan.Selection;

        InspectView _inspect;
        int _inspected;
        MulliganView _mulligan;
        GameOverView _gameOver;
        ChoiceBanner _choice;
        DevPanel _dev;
        HelpView _help;
        DropZone _field;
        RectTransform _finger;

        const float HoldToPeek = 0.25f;  // seconds a finger rests on a hand card before it shows large
        const float LiftToPlay = 50f;    // canvas units a finger moves up, while reading the hand, to play the card

        CardView _source;   // the card the pointer went down on: its CardInput sends the drag events
        CardView _dragged;  // the card being moved; after sliding along the hand, not the source
        bool _arrowMode;
        CardView _touchPress;   // a finger down on a hand card
        float _touchPressTime;
        Vector2 _touchAt;       // where that finger is, in screen pixels
        bool _scrubbing;        // reading the hand: the card under the finger shows large
        float _scrubLow;        // the finger's lowest point while reading, in screen pixels
        bool _skipTap;          // the press showed a card large: letting go isn't a tap
        Canvas _canvas;
        readonly List<RaycastResult> _hits = new List<RaycastResult>();
        readonly List<GameAction> _options = new List<GameAction>();
        GameAction _hover;

        static readonly Color PlayLabel = Palette.Hex("#2F8A27");
        static readonly Color BadgeRed = Palette.Hex("#C42A3A");

        void Start()
        {
            Ui.Theme = Board.Theme;
            _canvas = Board.Root.GetComponentInParent<Canvas>().rootCanvas;
            Board.InputHandler = this;
            var root = Board.Root;
            int below = root.Find("Fade").GetSiblingIndex() + 1;

            _field = DropZone.Create("PlayZone", root, Palette.GlowPlayable, PlayLabel, 0.18f);
            // Around your row of units, a little larger than the fullest row can be.
            var row = Board.HumanUnits;
            Ui.Anchor(_field.Rect, row.anchorMin, new Vector2(0.5f, 0.5f), row.anchoredPosition, BoardView.RowSize + Vector2.one * 24f);
            _field.PlaceLabel(new Vector2(0.5f, 1), new Vector2(0.5f, 0.5f), Vector2.zero);
            _field.Rect.SetSiblingIndex(below);

            Arrow = ArrowView.Create(Board.TopLayer);
            _finger = Ui.Node("Finger", Board.TopLayer);
            _finger.sizeDelta = new Vector2(34, 34);
            Ui.Img(_finger, Board.Theme.Dot, Color.white.WithAlpha(0.35f));
            Ui.Img(Ui.Stretch("Edge", _finger, 0, 0, 0, 0), Board.Theme.TargetRing, Color.white);
            _finger.gameObject.SetActive(false);

            _inspect = InspectView.Create(root, Board.CardPrefab);
            _inspect.ActionChosen += a => CommandIssued?.Invoke(new ActionCommand(a));
            _inspect.Refused += reason => Board.Toast(reason);
            _inspect.Stepped += StepInspect;
            _mulligan = MulliganView.Create(root, Board.CardPrefab);
            _mulligan.KeepRequested += putBack => CommandIssued?.Invoke(new MulliganCommand(putBack));
            _gameOver = GameOverView.Create(root);
            _gameOver.NewGameRequested += () => NewGameRequested?.Invoke();
            _choice = ChoiceBanner.Create(root);
            _choice.AnswerChosen += a => CommandIssued?.Invoke(new ActionCommand(a));
            _help = HelpView.Create(root, Board.CardPrefab);
            Board.HelpButton.onClick.AddListener(() => _help.Show(Board.Defs));
            _dev = DevPanel.Create(root);
            _dev.ScenarioRequested += (scenario, seed) => ScenarioRequested?.Invoke(scenario, seed);
        }

        /// <summary>Shows the screens that depend on the phase: mulligan and game over.</summary>
        public void OnStateChanged(GameState s, IReadOnlyDictionary<string, CardDef> defs, string opponentName)
        {
            if (s.InMulligan && s.HumanDecides) _mulligan.Show(s, defs);
            else _mulligan.Hide();
            if (s.game_over) _gameOver.Show(s, opponentName);
            else _gameOver.Hide();
            if (_inspect.IsOpen) _inspect.Hide();

            // An ability waiting on your choice: the answers, and a gold ring on each card it can pick.
            if (s.pending != null && !s.game_over && s.pending.chooser == s.human_seat) _choice.Show(s, defs);
            else _choice.Hide();
            foreach (var a in s.legal_actions)
                if (a.type == ActionTypes.ChooseTarget && a.target.HasValue)
                    Board.CardByUid(a.target.Value)?.SetChoiceRing(true);
            // The unit whose ability is asking (an action card's isn't on the board) glows gold.
            if (s.pending != null && s.pending.chooser == s.human_seat && !s.game_over)
                Board.CardByUid(s.pending.source)?.SetMark(CardMark.Selected);
            _dev.transform.SetAsLastSibling();
            if (_help.IsOpen) _help.transform.SetAsLastSibling();  // the AI may move while you read it
        }

        // --- taps

        public void OnCardTap(CardView card)
        {
            if (_skipTap)
            {
                _skipTap = false;
                return;
            }
            if (_dragged != null || Board.State == null || card.Def == null) return;
            var s = Board.State;
            if (Interactive && s.pending != null)
            {
                // Answering "choose a card": the tapped card, if it's one of the candidates.
                foreach (var a in s.legal_actions)
                    if (a.type == ActionTypes.ChooseTarget && a.target == card.Uid)
                    {
                        Interactive = false;
                        CommandIssued?.Invoke(new ActionCommand(a));
                        return;
                    }
            }
            Inspect(card);
        }

        /// <summary>The cards the inspect arrows step through: your hand, from a hand card; nothing, from the board.</summary>
        List<int> InspectOrder(int uid)
        {
            var order = new List<int>();
            if (!Board.IsInHumanHand(uid)) return order;
            foreach (var c in Board.State.Human.hand)
                if (Board.CardByUid(c.uid)?.Def != null) order.Add(c.uid);
            return order;
        }

        void Inspect(CardView card)
        {
            var s = Board.State;
            CardInstance instance = Find(s.Human.hand, card.Uid) ?? Find(s.Human.play, card.Uid) ?? Find(s.Opponent.play, card.Uid);
            string owner = Board.IsInHumanHand(card.Uid) ? UiText.InYourHand
                : Board.IsHumanUnit(card.Uid) ? UiText.YourUnit : UiText.OpponentsUnit;
            _inspect.Show(card.Def, instance, owner, Board.IsInHumanHand(card.Uid), s);
            var order = InspectOrder(card.Uid);
            _inspected = card.Uid;
            _inspect.SetPosition(order.IndexOf(card.Uid) + 1, order.Count);
        }

        void StepInspect(int step)
        {
            var order = InspectOrder(_inspected);
            int at = order.IndexOf(_inspected) + step;
            var card = at >= 0 && at < order.Count ? Board.CardByUid(order[at]) : null;
            if (card != null) Inspect(card);
        }

        static CardInstance Find(List<CardInstance> cards, int uid)
        {
            if (cards == null) return null;
            foreach (var c in cards) if (c.uid == uid) return c;
            return null;
        }

        // --- reading the hand

        Camera EventCamera => _canvas.renderMode == RenderMode.ScreenSpaceOverlay ? null : _canvas.worldCamera;

        /// <summary>Nothing else is going on: no drag, and no overlay over the hand.</summary>
        bool CanPeek => Board.State != null && _dragged == null && !_inspect.IsOpen && !_help.IsOpen &&
                        !Board.State.InMulligan;

        void Update()
        {
            if (Board.State == null || _inspect == null) return;
            int peek = -1;
            if (CanPeek)
            {
                if (_touchPress != null)
                {
                    if (!_scrubbing && Time.unscaledTime - _touchPressTime >= HoldToPeek) StartScrub();
                    peek = _scrubbing ? Board.HandCardAt(_touchAt, EventCamera, true) : Board.Peeked;
                }
                else if (Mouse.current != null && Pointer.current == Mouse.current)
                {
                    var at = Mouse.current.position.ReadValue();
                    // Only when a hand card is what the mouse is over, so overlays and the log block it.
                    var top = CardUnder(at);
                    if (top != null && Board.IsInHumanHand(top.Uid))
                    {
                        peek = Board.HandCardAt(at, EventCamera, false);
                        if (peek < 0) peek = top.Uid;  // over the large card itself, above the fan
                    }
                }
            }
            Board.SetPeek(peek);
        }

        /// <summary>The card the pointer is over, if a card is the topmost thing there.</summary>
        CardView CardUnder(Vector2 screen)
        {
            if (EventSystem.current == null) return null;
            _hits.Clear();
            EventSystem.current.RaycastAll(new PointerEventData(EventSystem.current) { position = screen }, _hits);
            return _hits.Count > 0 ? _hits[0].gameObject.GetComponentInParent<CardView>() : null;
        }

        void StartScrub()
        {
            _scrubbing = true;
            _skipTap = true;
            _scrubLow = _touchAt.y;
        }

        public void OnCardPress(CardView card, PointerEventData e)
        {
            _skipTap = false;
            if (!CardInput.IsTouch(e) || Board.State == null || !Board.IsInHumanHand(card.Uid)) return;
            _touchPress = card;
            _touchPressTime = Time.unscaledTime;
            _touchAt = e.position;
            _scrubbing = false;
        }

        public void OnCardRelease(CardView card, PointerEventData e)
        {
            if (card != _touchPress) return;
            _touchPress = null;
            _scrubbing = false;
            Board.SetPeek(-1);
        }

        // --- drags

        public bool OnCardDragStart(CardView card, PointerEventData e)
        {
            if (Board.State == null || _inspect.IsOpen) return false;
            int uid = card.Uid;
            if (card == _touchPress)
            {
                // A finger: straight up plays the card; along the hand (or after holding it) reads it.
                var moved = e.position - e.pressPosition;
                _touchAt = e.position;
                if (_scrubbing || Mathf.Abs(moved.x) > moved.y || !Interactive)
                {
                    if (!_scrubbing) StartScrub();
                    _source = card;
                    return true;
                }
            }
            if (!Interactive) return false;
            _options.Clear();
            _hover = null;
            if (Board.IsInHumanHand(uid))
            {
                StartPlayDrag(card);
            }
            else if (Board.IsHumanUnit(uid))
            {
                Collect(uid, ActionTypes.Attack, ActionTypes.AttackHero);
                if (_options.Count == 0) return false;
                _arrowMode = true;
                card.SetMark(CardMark.Selected);
                // Only legal targets light up: Guard, hidden Elusive units and so on are the server's call.
                foreach (var unit in Board.OpponentUnitViews())
                {
                    bool target = _options.Exists(a => a.type == ActionTypes.Attack && a.target == unit.Uid);
                    if (target) unit.SetTargetRing(TargetRing.Valid);
                    else unit.SetDimmed(true);
                }
                Board.SetHeroTarget(_options.Exists(a => a.type == ActionTypes.AttackHero), false);
            }
            else
            {
                return false;
            }
            _source = card;
            _dragged = card;
            _finger.gameObject.SetActive(true);
            _finger.SetAsLastSibling();
            OnCardDrag(card, e);
            return true;
        }

        /// <summary>Picks a hand card up to play it: it leaves the fan and follows the finger.</summary>
        void StartPlayDrag(CardView card)
        {
            _scrubbing = false;
            _touchPress = null;
            Board.SetPeek(-1);
            Collect(card.Uid, ActionTypes.Play);
            _arrowMode = false;
            card.Rect.DOKill();
            card.transform.SetParent(Board.TopLayer, true);
            card.SetMark(CardMark.None);
            if (_options.Count > 0) _field.Show(false, null);
            _dragged = card;
            _finger.gameObject.SetActive(true);
            _finger.SetAsLastSibling();
        }

        void Collect(int uid, params string[] types)
        {
            foreach (var a in Board.State.legal_actions)
                if (a.card == uid && Array.IndexOf(types, a.type) >= 0) _options.Add(a);
        }

        public void OnCardDrag(CardView source, PointerEventData e)
        {
            if (source != _source) return;
            if (_dragged == null)
            {
                // Reading the hand: once the finger moves up, play the card that's showing.
                _touchAt = e.position;
                _scrubLow = Mathf.Min(_scrubLow, e.position.y);
                var peeked = Board.CardByUid(Board.Peeked);
                if (!Interactive || peeked == null || e.position.y - _scrubLow < LiftToPlay * _canvas.scaleFactor) return;
                _options.Clear();
                _hover = null;
                StartPlayDrag(peeked);
            }
            var card = _dragged;
            RectTransformUtility.ScreenPointToLocalPointInRectangle(Board.TopLayer, e.position, e.pressEventCamera, out var p);
            _finger.anchoredPosition = p;
            if (!_arrowMode)
            {
                // Held above the finger, clear of its text, tilting with the motion.
                card.Rect.anchoredPosition = p + new Vector2(0f, 130f);
                float tilt = Mathf.Clamp(-e.delta.x * 0.6f, -8f, 8f);
                card.Rect.localRotation = Quaternion.Slerp(card.Rect.localRotation, Quaternion.Euler(0, 0, tilt), 0.3f);
                card.Rect.localScale = Vector3.Lerp(card.Rect.localScale, Vector3.one * 0.95f, 0.35f);
            }
            var hover = FindHover(e, card);
            if (hover != _hover)
            {
                ClearHover();
                _hover = hover;
                ShowHover();
            }
            if (_arrowMode)
            {
                Vector2 from = Board.ToTop(card.Rect.position);
                bool unit = _hover != null && _hover.type == ActionTypes.Attack;
                Vector2 to = unit ? Board.ToTop(Board.CardByUid(_hover.target.Value).Rect.position)
                    : _hover != null ? Board.ToTop(Board.OpponentHealthText.transform.position) : p;
                Arrow.Show(from, to, _hover == null ? Color.white : Palette.GlowTarget, _hover != null);
                Arrow.transform.SetAsLastSibling();
                _finger.SetAsLastSibling();
            }
        }

        /// <summary>A play counts where the held card's centre is, since it hangs above the finger; attacks follow the finger.</summary>
        GameAction FindHover(PointerEventData e, CardView card)
        {
            var cam = e.pressEventCamera;
            var centre = RectTransformUtility.WorldToScreenPoint(cam, card.Rect.position);
            foreach (var a in _options)
            {
                switch (a.type)
                {
                    case ActionTypes.Play:
                        if (_field.Contains(centre, cam)) return a;
                        break;
                    case ActionTypes.AttackHero:
                        if (RectTransformUtility.RectangleContainsScreenPoint(Board.OpponentHero, e.position, cam)) return a;
                        break;
                    case ActionTypes.Attack:
                        var target = a.target.HasValue ? Board.CardByUid(a.target.Value) : null;
                        if (target != null && RectTransformUtility.RectangleContainsScreenPoint(target.Rect, e.position, cam))
                            return a;
                        break;
                }
            }
            return null;
        }

        void ShowHover()
        {
            if (_hover == null) return;
            var preview = _hover.preview ?? new ActionResult();
            int me = Board.State.human_seat;
            switch (_hover.type)
            {
                case ActionTypes.Play:
                    _field.Show(true, string.Format(UiText.DropToPlay, preview.ManaFor(me)));
                    if (!_dragged.Def.IsAction) Board.ShowGhostSlot(true);  // action cards don't stay in play
                    Board.PreviewManaSpend(preview.ManaFor(me));
                    break;
                case ActionTypes.AttackHero:
                    Board.SetHeroTarget(true, true, preview.HeroDamageTo(1 - me));
                    _dragged.SetBadge(Outcome(preview, _dragged.Uid), BadgeRed);
                    break;
                case ActionTypes.Attack:
                    var target = Board.CardByUid(_hover.target.Value);
                    target.SetTargetRing(TargetRing.Hovered);
                    target.SetBadge(Outcome(preview, target.Uid), BadgeRed);
                    _dragged.SetBadge(Outcome(preview, _dragged.Uid), BadgeRed);
                    break;
            }
        }

        static string Outcome(ActionResult preview, int uid) =>
            preview.Defeats(uid) ? UiText.Defeated
            : preview.DamageTo(uid) > 0 ? string.Format(UiText.Takes, preview.DamageTo(uid)) : null;

        void ClearHover()
        {
            if (_hover == null) return;
            switch (_hover.type)
            {
                case ActionTypes.Play:
                    _field.Show(false, null);
                    Board.ShowGhostSlot(false);
                    Board.PreviewManaSpend(0);
                    break;
                case ActionTypes.AttackHero:
                    Board.SetHeroTarget(true, false);
                    _dragged.SetBadge(null, Color.clear);
                    break;
                case ActionTypes.Attack:
                    var target = Board.CardByUid(_hover.target.Value);
                    target.SetTargetRing(TargetRing.Valid);
                    target.SetBadge(null, Color.clear);
                    _dragged.SetBadge(null, Color.clear);
                    break;
            }
            _hover = null;
        }

        public void OnCardDragEnd(CardView source, PointerEventData e)
        {
            if (source != _source) return;
            _source = null;
            var card = _dragged;
            if (card == null)
            {
                // Let go while reading the hand: nothing happens.
                _scrubbing = false;
                _touchPress = null;
                Board.SetPeek(-1);
                return;
            }
            var chosen = _hover;
            ClearHover();
            _field.Hide();
            Board.SetHeroTarget(false, false);
            Arrow.Hide();
            _finger.gameObject.SetActive(false);
            _dragged = null;
            _options.Clear();
            if (chosen != null)
            {
                Interactive = false;
                CommandIssued?.Invoke(new ActionCommand(chosen));  // the card stays put until the new state moves it
            }
            else
            {
                // Dropped on the field but it can't be played now: say why, then snap back.
                string reason = Find(Board.State.Human.hand, card.Uid)?.unusable;
                var centre = RectTransformUtility.WorldToScreenPoint(e.pressEventCamera, card.Rect.position);
                if (reason != null && RectTransformUtility.RectangleContainsScreenPoint(_field.Rect, centre, e.pressEventCamera))
                    Board.Toast(reason);
                Board.Relayout();
            }
        }

        // --- drop zones

        /// <summary>A flat rounded rectangle: faint for an option, bright with a label under the finger.</summary>
        class DropZone
        {
            public RectTransform Rect;
            Image _fill, _edge;
            RectTransform _label;
            TMP_Text _labelText;
            Color _colour;
            float _fillAlpha;

            public static DropZone Create(string name, RectTransform parent, Color colour, Color labelBg, float fillAlpha)
            {
                var z = new DropZone { _colour = colour, _fillAlpha = fillAlpha };
                z.Rect = Ui.Node(name, parent);
                z._fill = Ui.Rounded(Ui.Stretch("Fill", z.Rect, 0, 0, 0, 0), Color.white, 20);
                z._edge = Ui.Outline(Ui.Stretch("Edge", z.Rect, 0, 0, 0, 0), Color.white, 20);
                z._label = Ui.Node("Label", z.Rect);
                z._labelText = Ui.Pill(z._label, "", labelBg);
                z.Hide();
                return z;
            }

            public void PlaceLabel(Vector2 anchor, Vector2 pivot, Vector2 position) =>
                Ui.Anchor(_label, anchor, pivot, position, _label.sizeDelta);

            public void Show(bool bright, string label)
            {
                Rect.gameObject.SetActive(true);
                _fill.color = bright ? _colour.WithAlpha(_fillAlpha) : Color.white.WithAlpha(0.10f);
                _edge.color = bright ? _colour : Color.white.WithAlpha(0.35f);
                _edge.pixelsPerUnitMultiplier = Ui.SliceRadius / (bright ? 20f : 14f);
                _label.gameObject.SetActive(bright && !string.IsNullOrEmpty(label));
                if (bright) _labelText.text = label;
            }

            public void Hide() => Rect.gameObject.SetActive(false);

            public bool Contains(Vector2 screen, Camera cam) =>
                Rect.gameObject.activeSelf && RectTransformUtility.RectangleContainsScreenPoint(Rect, screen, cam);
        }
    }
}
