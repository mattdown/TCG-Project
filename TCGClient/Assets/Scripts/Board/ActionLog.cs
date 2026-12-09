using System.Collections.Generic;
using System.Text;
using DG.Tweening;
using Tcg.Protocol;
using Tcg.View;
using TMPro;
using UnityEngine;
using UnityEngine.UI;

namespace Tcg.Board
{
    /// <summary>
    /// What has happened this game. A narrow strip down the left edge shows the latest actions as
    /// chips (the acting card's art, rimmed in its player's colour, with the damage it dealt or the
    /// mana it cost); tapping the strip opens the whole history, one line per action, grouped by
    /// turn. Every line is the server's action text plus what its result says happened.
    /// </summary>
    public class ActionLog : MonoBehaviour
    {
        const float StripWidth = 46f, Chip = 38f, ChipGap = 6f, StripTop = 222f, StripHeight = 284f;
        const int MaxChips = 6;

        /// <summary>The strip on the board, for the rows of units to keep clear of.</summary>
        public RectTransform Strip { get; private set; }
        public bool IsOpen => _panel.gameObject.activeSelf;

        RectTransform _chips, _panel, _content;
        ScrollRect _scroll;
        TMP_Text _empty;
        readonly List<RectTransform> _chipViews = new List<RectTransform>();
        readonly List<(string header, string line)> _lines = new List<(string, string)>();
        string _lastHeader;

        public static ActionLog Create(BoardView board)
        {
            var root = board.Root;
            var log = root.gameObject.AddComponent<ActionLog>();

            // The strip: just under the top layer, so overlays and dragged cards cover it.
            log.Strip = Ui.Box("Log", root, 8, StripTop, StripWidth, StripHeight);
            log.Strip.SetSiblingIndex(board.TopLayer.GetSiblingIndex());
            Ui.Panel(log.Strip, 12, null, 0.6f).raycastTarget = true;
            var open = log.Strip.gameObject.AddComponent<Button>();
            open.transition = Selectable.Transition.None;
            open.onClick.AddListener(log.Open);
            Ui.Text(Ui.TopStrip("Title", log.Strip, 0, 5, 14), UiText.LogTitle, Ui.Theme.BodyBold, 10, Palette.SubtleText,
                TextAlignmentOptions.Center);
            log._chips = Ui.Stretch("Chips", log.Strip, 0, 22, 0, 4);

            // The history: a scrolling list over a dimmed board; a tap outside it closes it.
            log._panel = Ui.Stretch("History", root, 0, 0, 0, 0);
            Ui.Scrim(log._panel, "Scrim", 0.8f).onClick.AddListener(log.Close);
            var box = Ui.Node("Box", log._panel);
            Ui.Anchor(box, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero, new Vector2(640, 560));
            Ui.Panel(box, 14, Palette.Lantern.WithAlpha(0.45f), 0.92f).raycastTarget = true;  // taps on it don't close it
            Ui.Display(Ui.TopStrip("Title", box, 24, 16, 34), UiText.HistoryTitle, 24);
            var scroll = Ui.Stretch("Scroll", box, 24, 62, 24, 44);
            Ui.Img(scroll, null, Color.clear).raycastTarget = true;  // drags and the wheel scroll it
            var viewport = Ui.Stretch("Viewport", scroll, 0, 0, 0, 0);
            viewport.gameObject.AddComponent<RectMask2D>();
            log._content = Ui.Node("Content", viewport);
            log._content.anchorMin = new Vector2(0, 1);
            log._content.anchorMax = new Vector2(1, 1);
            log._content.pivot = new Vector2(0.5f, 1);
            log._content.offsetMin = log._content.offsetMax = Vector2.zero;
            var list = log._content.gameObject.AddComponent<VerticalLayoutGroup>();
            list.spacing = 6;
            list.childControlWidth = list.childControlHeight = true;
            list.childForceExpandWidth = true;
            list.childForceExpandHeight = false;
            log._content.gameObject.AddComponent<ContentSizeFitter>().verticalFit = ContentSizeFitter.FitMode.PreferredSize;
            log._scroll = scroll.gameObject.AddComponent<ScrollRect>();
            log._scroll.viewport = viewport;
            log._scroll.content = log._content;
            log._scroll.horizontal = false;
            log._scroll.movementType = ScrollRect.MovementType.Clamped;
            log._scroll.scrollSensitivity = 24f;
            log._empty = Ui.Body(Ui.Stretch("Empty", scroll, 0, 0, 0, 0), UiText.HistoryEmpty, 16, Palette.SubtleText,
                TextAlignmentOptions.Center);
            Ui.Body(Ui.TopStrip("Hint", box, 0, 560 - 34, 24), UiText.TapToClose, 14, Palette.SubtleText,
                TextAlignmentOptions.Center);
            log._panel.gameObject.SetActive(false);
            return log;
        }

        /// <summary>A new game: nothing has happened yet.</summary>
        public void Clear()
        {
            foreach (var chip in _chipViews) Destroy(chip.gameObject);
            _chipViews.Clear();
            _lines.Clear();
            _lastHeader = null;
            if (IsOpen) Rebuild();
        }

        /// <summary>
        /// Records <paramref name="action"/>, taken in <paramref name="before"/>. Call it before the
        /// board renders the new state, while the cards it names are still on the board.
        /// </summary>
        public void Record(GameAction action, GameState before, BoardView board, string opponentName)
        {
            if (action == null || before == null || !action.player.HasValue) return;
            if (action.type == ActionTypes.Mulligan || action.type == ActionTypes.KeepHand) return;
            int me = before.human_seat;
            bool mine = action.player.Value == me;
            var r = action.result ?? new ActionResult();
            string header = string.Format(UiText.LogTurn, before.turn, before.active_player == me ? UiText.You : opponentName);

            string Name(int uid)
            {
                foreach (var m in r.moves)
                    if (m.uid == uid && m.card_id != null && board.Defs.TryGetValue(m.card_id, out var def)) return def.name;
                return board.CardByUid(uid)?.Def?.name ?? "?";
            }
            string Hero(int player) => player == me ? UiText.YourHero : string.Format(UiText.TheirHero, opponentName);

            var sb = new StringBuilder();
            var accent = mine ? Palette.HumanAccent : Palette.OpponentAccent;
            sb.Append($"<color=#{ColorUtility.ToHtmlStringRGB(accent)}><b>{(mine ? UiText.You : opponentName)}</b></color>  ");
            sb.Append(action.text);
            sb.Append('.');
            foreach (var d in r.damage)
                if (d.amount > 0) sb.Append(' ').Append(string.Format(UiText.LogTook, Name(d.uid), d.amount));
            foreach (var p in r.hero_damage)
                if (p.amount > 0) sb.Append(' ').Append(string.Format(UiText.LogTook, Hero(p.player), p.amount));
            foreach (var h in r.healed)
                if (h.amount > 0) sb.Append(' ').Append(string.Format(UiText.LogHealed, Name(h.uid), h.amount));
            foreach (var p in r.hero_healed)
                if (p.amount > 0) sb.Append(' ').Append(string.Format(UiText.LogHealed, Hero(p.player), p.amount));
            foreach (var e in r.effects)
            {
                string what = e.kind == "stat" && e.stat == "power" ? $"{Signed(e.value)}/+0"
                    : e.kind == "stat" && e.stat == "health" ? $"+0/{Signed(e.value)}"
                    : e.kind == "keyword" ? CardText.KeywordLabel(e.keyword, e.value)
                    : e.kind == "freeze" ? UiText.Frozen : null;
                if (what != null) sb.Append(' ').Append(string.Format(UiText.LogGot, Name(e.uid), what));
            }
            foreach (int uid in r.defeated) sb.Append(' ').Append(string.Format(UiText.LogDefeated, Name(uid)));
            var drawn = new Dictionary<int, int>();
            foreach (var m in r.moves)
                if (m.from == Zones.Deck && m.to == Zones.Hand) drawn[m.player] = drawn.TryGetValue(m.player, out int k) ? k + 1 : 1;
            foreach (var kv in drawn)
                sb.Append(' ').Append(string.Format(UiText.LogDrew, kv.Key == me ? UiText.You : opponentName, kv.Value));
            _lines.Add((header != _lastHeader ? header : null, sb.ToString()));
            _lastHeader = header;
            if (IsOpen) Rebuild();

            // A chip for actions with a card to show: its art, and what it did in a number.
            var actor = action.card.HasValue ? board.CardByUid(action.card.Value) : null;
            if (actor == null || actor.Art.sprite == null) return;
            string badge = null;
            Color badgeColour = Palette.Health;
            if (action.type == ActionTypes.Attack && action.target.HasValue && r.DamageTo(action.target.Value) > 0)
                badge = $"−{r.DamageTo(action.target.Value)}";
            else if (action.type == ActionTypes.AttackHero && r.HeroDamageTo(1 - action.player.Value) > 0)
                badge = $"−{r.HeroDamageTo(1 - action.player.Value)}";
            else if (action.type == ActionTypes.Play)
            {
                badge = r.ManaFor(action.player.Value).ToString();
                badgeColour = Palette.Energy;
            }
            AddChip(actor.Art.sprite, accent, badge, badgeColour);
        }

        static string Signed(int v) => v >= 0 ? $"+{v}" : $"−{-v}";

        void AddChip(Sprite art, Color accent, string badge, Color badgeColour)
        {
            var chip = Ui.Node("Chip", _chips);
            Ui.Anchor(chip, new Vector2(0.5f, 1), new Vector2(0.5f, 1), Vector2.zero, new Vector2(Chip, Chip));
            var window = Ui.Stretch("Art", chip, 0, 0, 0, 0);
            Ui.Rounded(window, Color.white, 8);
            window.gameObject.AddComponent<Mask>().showMaskGraphic = false;
            var pic = Ui.Node("Picture", window);
            float aspect = art.rect.width / art.rect.height;
            Ui.Anchor(pic, new Vector2(0.5f, 0.5f), new Vector2(0.5f, 0.5f), Vector2.zero,
                aspect >= 1f ? new Vector2(Chip * aspect, Chip) : new Vector2(Chip, Chip / aspect));
            Ui.Img(pic, art, Color.white);
            Ui.Outline(Ui.Stretch("Rim", chip, -1, -1, -1, -1), accent, 8);
            if (badge != null)
            {
                var b = Ui.Node("Badge", chip);
                Ui.Anchor(b, new Vector2(1, 0), new Vector2(0.5f, 0.5f), new Vector2(-3, 4), new Vector2(22, 16));
                Ui.Rounded(b, badgeColour, Ui.Round);
                Ui.Number(Ui.Stretch("Value", b, 0, 0, 0, 0), badge, 11);
            }
            _chipViews.Insert(0, chip);  // newest on top
            while (_chipViews.Count > MaxChips)
            {
                Destroy(_chipViews[_chipViews.Count - 1].gameObject);
                _chipViews.RemoveAt(_chipViews.Count - 1);
            }
            for (int i = 0; i < _chipViews.Count; i++)
            {
                var c = _chipViews[i];
                c.DOKill();
                var y = new Vector2(0f, -i * (Chip + ChipGap));
                if (i == 0) c.anchoredPosition = y;
                else c.DOAnchorPos(y, 0.25f).SetEase(Ease.OutCubic);
            }
            chip.localScale = Vector3.one * 0.3f;
            chip.DOScale(1f, 0.3f).SetEase(Ease.OutBack);
        }

        public void Open()
        {
            _panel.gameObject.SetActive(true);
            _panel.SetAsLastSibling();
            Rebuild();
        }

        public void Close() => _panel.gameObject.SetActive(false);

        void Rebuild()
        {
            for (int i = _content.childCount - 1; i >= 0; i--)
            {
                var old = _content.GetChild(i);
                old.SetParent(null, false);  // out of the layout now; Destroy waits for the frame's end
                Destroy(old.gameObject);
            }
            _empty.gameObject.SetActive(_lines.Count == 0);
            foreach (var (header, line) in _lines)
            {
                if (header != null)
                {
                    var h = Ui.Display(Ui.Node("Turn", _content), header, 16, TextAlignmentOptions.Left);
                    h.color = Palette.Firefly;
                }
                Ui.Body(Ui.Node("Line", _content), line, 15, Palette.LanternText);
            }
            Canvas.ForceUpdateCanvases();
            _scroll.verticalNormalizedPosition = 0f;  // the latest at the bottom, in view
        }
    }
}
