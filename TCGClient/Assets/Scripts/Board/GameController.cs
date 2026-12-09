using System.Collections;
using System.Collections.Generic;
using Newtonsoft.Json.Linq;
using Tcg.Protocol;
using Tcg.View;
using UnityEngine;

namespace Tcg.Board
{
    /// <summary>
    /// The client flow from docs/client-protocol.md: card_set, deck_options and the deck choice,
    /// new_game, then render each state.
    /// The human acts by dragging, by the inspect buttons, or with END TURN; the AI's decisions
    /// run one ai_move at a time so each can be shown, animated from the server's action results.
    /// </summary>
    public class GameController : MonoBehaviour
    {
        public NetworkClient Network;
        public BoardView Board;
        public BoardInteraction Interaction;

        [Tooltip("neural, heuristic or random.")]
        public string Opponent = "neural";
        [Tooltip("Used when the server has no trained model for the neural opponent.")]
        public string FallbackOpponent = "heuristic";
        public int HumanSeat = 0;
        [Tooltip("Negative: a random game each time.")]
        public int Seed = -1;
        [Tooltip("Pause between the AI's decisions, in seconds.")]
        public float AiStepDelay = 0.6f;
        [Tooltip("How long the opponent's played cards and abilities stay up to read; a tap skips it.")]
        public float ReadHold = 10f;

        readonly Dictionary<string, CardDef> _cards = new Dictionary<string, CardDef>();
        GameState _state;
        string _opponentName = "";
        bool _busy;
        JObject _scenario;  // the dev panel's last scenario: NEW GAME replays it
        int? _scenarioSeed;
        GraphOverlay _graph;
        ActionLog _log;
        DeckOptionsResponse _deckOptions;  // what the deck choice offers; no classes: no choice
        DeckChoice _deck;                  // the last deck chosen; dev scenarios reuse it
        DeckChoice _opponentDeck;          // the AI's: a random class's best deck, or null for a random one
        DeckChoiceView _deckChoice;

        void Start()
        {
            Network.ConnectionError += OnConnectionError;
            Board.EndTurnButton.onClick.AddListener(OnEndTurnPressed);
            Board.SpareSporeButton.onClick.AddListener(() =>
            {
                var spore = _state != null ? Commands.Find(_state, x => x.type == ActionTypes.SpareSpore) : null;
                if (spore != null) Execute(new ActionCommand(spore));
            });
            Interaction.CommandIssued += Execute;
            Interaction.NewGameRequested += () => ChooseDeck();
            Interaction.ScenarioRequested += (scenario, seed) =>
            {
                _scenario = scenario;
                _scenarioSeed = seed;
                NewGame(Opponent);
            };
            _log = ActionLog.Create(Board);
            Board.LogStrip = _log.Strip;
            _graph = GraphOverlay.Create(Board.Root, Board);
            _graph.Requested += RequestGraph;
            _graph.NodeRequested += RequestGraphNode;
            _graph.LayerRequested += RequestGraphLayer;
            SetBusy(true);
            Network.Send<CardSetResponse>(new Request("card_set"), OnCardSet);
        }

        /// <summary>Fetches the state graph for the GNN overlay; it follows every new state while open.</summary>
        void RequestGraph()
        {
            if (_state == null) return;
            Network.Send<GraphResponse>(new Request("graph"), r =>
            {
                if (r.Ok) _graph.Show(r.graph);
                else Debug.LogWarning($"Graph request failed: {r.msg}");
            });
        }

        void RequestGraphNode(int node)
        {
            if (_state == null) return;
            Network.Send<GraphNodeResponse>(new GraphNodeRequest(node), r =>
            {
                if (r.Ok) _graph.ShowNode(r.node);
                else Debug.LogWarning($"Graph node request failed: {r.msg}");
            });
        }

        void RequestGraphLayer(int node, int layer)
        {
            if (_state == null) return;
            Network.Send<GraphLayerResponse>(new GraphLayerRequest(node, layer), r =>
            {
                if (r.Ok) _graph.ShowLayer(r.layer);
                else Debug.LogWarning($"Graph layer request failed: {r.msg}");
            });
        }

        void OnCardSet(CardSetResponse r)
        {
            if (!Check(r)) return;
            _cards.Clear();
            foreach (var c in r.cards) _cards[c.id] = c;
            CardText.Keywords = r.keywords ?? new Dictionary<string, KeywordInfo>();
            CardText.Aspects = r.aspects ?? new Dictionary<string, AspectInfo>();
            Debug.Log($"Card set {r.name}: {_cards.Count} cards");
            Network.Send<DeckOptionsResponse>(new Request("deck_options"), options =>
            {
                // An older server without deck_options: no choice, its default deck.
                _deckOptions = options.Ok ? options : null;
                ChooseDeck();
            });
        }

        /// <summary>Opens the deck choice, or starts straight away when the set has no classes to choose from.</summary>
        void ChooseDeck(string error = null)
        {
            if (_deckOptions == null || _deckOptions.classes == null || _deckOptions.classes.Count == 0)
            {
                if (error == null) NewGame(Opponent);
                return;
            }
            if (_deckChoice == null)
            {
                _deckChoice = DeckChoiceView.Create(Board.Root);
                _deckChoice.Chosen += deck =>
                {
                    _deck = deck;
                    _opponentDeck = _deckChoice.OpponentDeck;
                    NewGame(Opponent);
                };
            }
            SetBusy(true);
            Board.ShowMessage(null);
            _deckChoice.Show(_deckOptions, error);
        }

        void NewGame(string opponent)
        {
            SetBusy(true);
            int? seed = _scenarioSeed ?? (Seed >= 0 ? Seed : (int?)null);
            Network.Send<StateResponse>(new NewGameRequest(opponent, HumanSeat, seed, _scenario, _deck, _opponentDeck), r =>
            {
                if (!r.Ok && opponent != FallbackOpponent && !string.IsNullOrEmpty(FallbackOpponent))
                {
                    Debug.LogWarning($"new_game with {opponent} failed ({r.msg}); trying {FallbackOpponent}");
                    NewGame(FallbackOpponent);
                    return;
                }
                if (!r.Ok && _deck != null)
                {
                    Debug.LogWarning($"Server error: {r.msg}");
                    ChooseDeck(r.msg);  // pick another deck
                    return;
                }
                if (!Check(r)) return;
                _opponentName = r.opponent;
                _state = null;  // a fresh board: nothing to animate from
                _log.Clear();
                Board.ShowMessage(null);
                StartCoroutine(Advance(r));
            });
        }

        /// <summary>True while a request is in flight or a reply is being shown.</summary>
        public bool Busy => _busy;

        /// <summary>Sends the human's command, one act per step; only its last reply is shown.</summary>
        public void Execute(IGameCommand command)
        {
            var action = !_busy && _state != null && _state.HumanDecides ? command.NextAction(_state) : null;
            if (action == null)
            {
                Board.Relayout();
                return;
            }
            SetBusy(true);
            Send(command, action);
        }

        void Send(IGameCommand command, GameAction action)
        {
            Network.Send<StateResponse>(new ActRequest(action.index), r =>
            {
                if (!Check(r)) return;
                Debug.Log($"You: {r.action.text}");
                var next = r.state.HumanDecides ? command.NextAction(r.state) : null;
                if (next != null)
                {
                    _state = r.state;  // a middle step: not shown
                    Send(command, next);
                    return;
                }
                StartCoroutine(Advance(r));
            });
        }

        void OnEndTurnPressed()
        {
            if (_busy || _state == null) return;
            var action = EndTurnAction(_state);
            if (action == null) return;
            Board.SetEndTurnButton(false);
            Execute(new ActionCommand(action));
        }

        /// <summary>Shows a reply's action and state, then hands the decision to the AI if it's theirs.</summary>
        IEnumerator Advance(StateResponse r)
        {
            SetBusy(true);
            bool fromOpponent = _state != null && r.action != null && r.action.player.HasValue &&
                                r.action.player.Value != _state.human_seat;
            if (fromOpponent)
            {
                Debug.Log($"{_opponentName}: {r.action.text}");
                yield return Board.ShowAction(r.action, Interaction.Arrow);
            }
            bool animate = _state != null;
            if (animate) yield return Board.Bash(r.action);
            if (animate) yield return Board.PlayOut(r.action, ReadHold);
            _log.Record(r.action, _state, Board, _opponentName);
            _state = r.state;
            Board.Render(_state, _cards, _opponentName, animate, r.action);
            // The last blow lands, and its numbers float away, before the game over screen.
            if (animate && _state.game_over) yield return new WaitForSeconds(Mathf.Max(Board.ResultTime, Board.LayoutTime) + 0.4f);
            Interaction.OnStateChanged(_state, _cards, _opponentName);
            _graph.transform.SetAsLastSibling();
            if (_graph.IsOpen) RequestGraph();

            if (!_state.game_over && !_state.HumanDecides)
            {
                Board.SetEndTurnButton(false);
                yield return new WaitForSeconds(AiStepDelay);
                Network.Send<StateResponse>(new Request("ai_move"), ai =>
                {
                    if (Check(ai)) StartCoroutine(Advance(ai));
                });
                yield break;
            }
            SetBusy(false);
        }

        void SetBusy(bool busy)
        {
            _busy = busy;
            Interaction.Interactive = !busy && _state != null && _state.HumanDecides;
            Board.SetEndTurnGlow(!busy && NothingLeftButEndTurn(_state));
            Board.SetEndTurnButton(!busy && _state != null && EndTurnAction(_state) != null);
        }

        /// <summary>
        /// Your main-phase decision with only END TURN left to do (the Spare Spore alone doesn't
        /// count: it only matters if there's something to spend the mana on).
        /// </summary>
        static bool NothingLeftButEndTurn(GameState s)
        {
            if (s == null || !s.HumanDecides || s.InMulligan || s.pending != null) return false;
            bool canEnd = false;
            foreach (var a in s.legal_actions)
            {
                if (a.type == ActionTypes.EndTurn) canEnd = true;
                else if (a.type != ActionTypes.SpareSpore) return false;
            }
            return canEnd;
        }

        /// <summary>END TURN's action, while it's legal (not during the mulligan or after the game).</summary>
        static GameAction EndTurnAction(GameState s) => Commands.Find(s, a => a.type == ActionTypes.EndTurn);

        bool Check(Response r)
        {
            if (r.Ok) return true;
            Debug.LogWarning($"Server error: {r.msg}");
            Board.ShowMessage(r.msg);
            SetBusy(false);
            Board.Relayout();
            return false;
        }

        void OnConnectionError(string msg)
        {
            Debug.LogError(msg);
            Board.ShowMessage(msg);
            SetBusy(false);
            Board.Relayout();
            // Still starting up: keep trying until the server answers.
            if (_cards.Count == 0)
            {
                SetBusy(true);
                Network.Send<CardSetResponse>(new Request("card_set"), OnCardSet);
            }
        }
    }
}
