namespace Tcg.View
{
    /// <summary>
    /// The client's own chrome strings. Game terms and card names come from the server; these are
    /// the few labels the mockup adds around them, kept here so the game can be renamed in one place.
    /// </summary>
    public static class UiText
    {
        public const string You = "You";
        public const string Deck = "Deck";
        public const string Hand = "Hand";
        public const string Turn = "Turn";
        public const string NewGame = "New Game";
        public const string EndTurn = "End Turn";
        public const string Connecting = "Connecting to the game server…";
        public const string YouWin = "You win!";
        public const string YouLose = "You lose";
        public const string Draw = "Draw";

        // Drop zones: {0} is the number from the action's preview.
        public const string DropToPlay = "Drop to play · {0} mana";
        public const string Defeated = "Defeated";
        public const string Takes = "Takes {0}";
        public const string Frozen = "Frozen";

        // Inspect.
        public const string TapToClose = "Tap anywhere to close";
        public const string PlayButton = "Play";
        public const string Previous = "◀", Next = "▶";
        public const string InspectCount = "{0} / {1}";
        public const string YourUnit = "Your unit";
        public const string OpponentsUnit = "Opponent’s unit";
        public const string InYourHand = "In your hand";
        public const string Attacked = "Attacked";
        public const string Fresh = "Fresh";
        public const string DamageChip = "Damage {0}";
        public const string HealthTitle = "Health {0} of {1}";
        public const string HealthText = "This unit has taken {0} damage. The heart shows the health it has left.";

        // Abilities.
        public const string ChooseHint = "Tap a highlighted card";
        public const string HideChoice = "Hide";
        public const string ShowChoice = "Show choice";
        public const string OpponentPlays = "{0} plays";
        public const string OpponentAbility = "{0}’s ability";
        public const string TapToContinue = "Tap to continue";
        public const string CardTextTitle = "Card text";
        public const string FrozenChip = "Frozen: can't attack next turn";
        public const string HiddenChip = "Hidden until it attacks";

        // The action log and its history. {0}: a card's or hero's name, {1}: an amount.
        public const string LogTitle = "Log";
        public const string HistoryTitle = "History";
        public const string HistoryEmpty = "Nothing has happened yet.";
        public const string LogTurn = "Turn {0} · {1}";  // {0}: the turn, {1}: whose it is
        public const string YourHero = "Your hero";
        public const string TheirHero = "{0}’s hero";    // {0}: the opponent's name
        public const string LogTook = "{0} took {1} damage.";
        public const string LogHealed = "{0} healed {1}.";
        public const string LogGot = "{0} got {1}.";      // {1}: "+2/+0", a keyword, Frozen
        public const string LogDefeated = "{0} was defeated.";
        public const string LogDrew = "{0} drew {1}.";    // {0}: You or the opponent's name, {1}: how many cards

        // Dev scenario panel.
        public const string DevButton = "DEV";
        public const string DevTitle = "Start a scenario";
        public const string DevHelp = "One key per line or separated by ;  Keys: hand, play, opponent_play, opponent_hand (card IDs, comma-separated; add \"attacked\" or \"damage=N\" after an ID in play), mana, opponent_mana, health, opponent_health, seed.";
        public const string DevStart = "Start";
        public const string DevClose = "Close";
        public const string DevDefault = "mana: 5\nopponent_health: 10\nseed: 1";

        // GNN overlay. Node and edge type names come from the server.
        public const string GraphButton = "GNN";
        public const string GraphTitle = "State graph";
        public const string GraphNodes = "Nodes";
        public const string GraphEdges = "Edges";
        public const string GraphLoading = "Loading the graph…";
        public const string GraphGnn = "GNN embeddings after layer {0} of {1}";  // {0}, {1}: layer numbers
        public const string GraphFeatures = "Input features: the server has no GNN model";
        public const string GraphHint = "Each column is a node's vector: <color=#F4F5F7>light</color> positive, <color=#8A9099>dark</color> negative. Tap an edge type to hide it, or a node to see what goes into it.";
        public const string GraphYou = "You";
        public const string GraphOpponent = "Opponent";
        public const string GraphGlobal = "Turn and phase";
        public const string GraphAbilityOf = "Ability step of {0}";  // {0}: the card's name
        public const string PolicyTitle = "Policy and value";
        // {0}: the slot names, each in its line colour.
        public const string PolicyKey = "Hover an action (tap to keep it) to see what the policy head reads: {0}";
        public static readonly string[] PolicySlots = { "actor", "target", "context", "option", "global" };
        public const string PolicyValueKey = "The value head reads: {0}";
        public static readonly string[] ValueSlots = { "global", "you", "opponent" };
        public const string PolicyValue = "Value: reads global and both players";
        public const string PolicyNoActions = "Not your decision: your actions show when you choose.";
        public const string PolicyMore = "+{0} more";
        // Node popup (tap a node in the GNN overlay).
        public const string NodeClose = "Close";
        public const string NodeSubtitle = "{0} node · {1}-number embedding after {2} layers · read by {3}";  // {0} type, {1} size, {2} layers, {3} head slots
        public const string NodeNoModel = "{0} node · the server has no GNN model, so only the input features";  // {0}: node type
        public const string NodeReadByNothing = "nothing";
        public const string NodeGroup = "{0} · {1}";  // {0}: group name, {1}: its size
        public const string NodeAllZero = "all zero";
        public const string NodeMore = "+{0} more";
        public const string NodeLayer = "Layer {0}";
        public const string NodeLayerOps = "GATv2 · {0} heads\nΣ over edge types\nx + ReLU(Σ) → norm";  // {0}: heads
        public const string NodeFinal = "final";
        public const string NodeMessages = "Messages in, by edge type. Number: the size (length) of the vector that edge type adds to this node in the layer, before ReLU and LayerNorm; the bar compares it with the layer's biggest. Below: the attention each neighbour gets (averaged over the heads; adds up to 1 per edge type).";
        public const string NodeReverse = "{0} (reverse of {1})";  // {0}: edge type, {1}: the forward type
        public const string NodeFootnote = "Vectors are averaged down to 16 numbers, each on its own scale: light positive, dark negative. Tap a layer to see its steps.";
        // Layer popup (tap a layer in the node popup).
        public const string LayerTitle = "Layer {0} of {1} · {2}";  // {0} layer, {1} layers, {2} node name
        public const string LayerSubtitle = "GATv2 for each edge type, shown one head at a time: score = a · LeakyReLU(W<sub>l</sub>x<sub>j</sub> + W<sub>r</sub>x<sub>i</sub>), attention = softmax of the scores over the neighbours. Then: add the messages, ReLU, add the input back, LayerNorm";
        public const string LayerHead = "head";
        public const string LayerHeads = "×{0}";  // {0}: heads
        public static readonly string[] LayerColumns = { "W<sub>l</sub>x<sub>j</sub>", "W<sub>r</sub>x<sub>i</sub>", "score", "attention", "attention · W<sub>l</sub>x<sub>j</sub>" };
        public const string LayerSchematic = "Head {0}: each neighbour's line is as thick as its attention";  // {0}: head number
        public const string LayerNode = "x<sub>i</sub>";
        public const string LayerNeighbourNode = "x<sub>j</sub>";
        public const string LayerHeadSum = "Σ: head {0}'s part";  // {0}: head number
        public const string LayerJoined = "{0} heads joined + bias";  // {0}: heads
        public const string LayerLength = "length {0}";  // {0}: a vector's length
        public static readonly string[] LayerSteps = { "x<sub>i</sub> going in", "Σ: the messages added", "ReLU(Σ)", "x<sub>i</sub> + ReLU(Σ)", "LayerNorm: after layer {0}" };
        public const string LayerFormula = "For each head: score = a · LeakyReLU(W<sub>l</sub>x<sub>j</sub> + W<sub>r</sub>x<sub>i</sub>), slope {0}; a turns the {2} numbers into one.  attention = softmax of the scores over the neighbours.  The head's part = Σ attention · W<sub>l</sub>x<sub>j</sub>, {2} numbers.  The {1} heads' parts are joined end to end ({3} numbers), + bias: the edge type's message.  W<sub>l</sub>, W<sub>r</sub>, a and the bias belong to the head, the edge type and the layer.";  // {0} slope, {1} heads, {2} numbers per head, {3} hidden

        // Help screen. Keyword rules and class names come from the server's card_set.
        public const string HelpTitle = "How to read a card";
        public const string HelpKeywords = "Keywords";
        public const string HelpClasses = "Classes";
        public const string HelpCost = "Cost";
        public const string HelpCostText = "Mana to play it";
        public const string HelpName = "Name";
        public const string HelpNameText = "and its subtitle";
        public const string HelpRules = "Rules text";
        public const string HelpRulesText = "Keywords first, then what it does";
        public const string HelpAttack = "Attack";
        public const string HelpAttackText = "Damage it deals when it fights";
        public const string HelpHealth = "Health";
        public const string HelpHealthText = "Damage it can take. Red means hurt";
        public const string HelpJob = "Job";
        public const string HelpJobText = "Other cards can count or boost a job";
        // {0}, {1}: the raised / lowered stat colours; {2}: the Charge keyword's name.
        public const string HelpNoteStats = "<color=#{0}><b>Green</b></color> numbers are raised, <color=#{1}><b>red</b></color> are lowered.";
        public const string HelpNoteFresh = "A unit can’t attack the turn it’s played (unless it has {0}).";
        public const string HelpNoteFrozen = "<color=#BFE9FF><b>❄ Frozen</b></color> units skip their next attack.";

        // Deck choice, before each game. Class names and play styles come from the server's deck_options.
        public const string DeckTitle = "Choose your deck";
        public const string DeckHelp = "A class plays its own cards and neutral ones. Best deck: the strongest one the deck search found for that class.";
        public const string RandomCards = "Random cards";
        public const string RandomDeck = "Random deck";
        public const string BestDeck = "Best deck";
        public const string OpponentBestDeck = "Opponent plays a best deck (a random class's)";
        public const string Check = "✓";
        public const string StyleSeparator = " · ";
        // Each player's deck beside their hero: {0} is the class's name.
        public const string BestDeckLabel = "{0} · best deck";
        public const string ClassDeckLabel = "{0} · random deck";
        public const string MixedDeckLabel = "Mixed deck";

        // Mulligan and game over.
        public const string MulliganTitle = "Choose cards to put back";
        public const string MulliganText = "Tap the cards to put back (tap again to keep one). You draw a new card for each.";
        public const string PutBack = "Put back";
        public const string Confirm = "Confirm";
        public const string FinalScore = "{0} {1} · {2} {3}";
    }
}
