using System.Globalization;
using System.IO;
using System.Security.Cryptography;
using System.Text;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Text.RegularExpressions;
using Microsoft.Data.Sqlite;

namespace AgentOrange;

/// <summary>One of a project's stages, such as Alpha. Its id never changes, so it can be renamed.</summary>
public sealed record Stage(string Id, string Name, double Order);

/// <summary>
/// A card on one of a project's card pages, such as one character. Board is the stage and page
/// it's on, and it has a board of nodes of its own.
/// </summary>
public sealed record BoardCard(string Id, string Board, string Name, double Order);

/// <summary>
/// What an asset is, the card it belongs to if any, the ids of the project's tags it has, and the
/// day it's to be delivered by, as yyyy-MM-dd on the calendar. One with a day is a task.
/// </summary>
public sealed record AssetDetails(string? Type = null, string? Owner = null, string[]? Tags = null, string? Due = null, string? Status = null);

/// <summary>
/// Where an asset is in being made, kept with its details. One saved before assets had a status has
/// none, and counts as delivered once it has its deliverable, and to do until then.
/// </summary>
public static class AssetStatus
{
    public const string ToDo = "to_do";
    public const string InProgress = "in_progress";
    public const string NeedsReview = "needs_review";
    public const string Delivered = "delivered";

    /// <summary>Each status with what it's called, in the order an asset goes through them.</summary>
    public static readonly (string Id, string Name)[] All = [(ToDo, "To do"), (InProgress, "In progress"), (NeedsReview, "Needs review"), (Delivered, "Delivered")];

    public static string NameOf(string id) => All.FirstOrDefault(each => each.Id == id).Name ?? "To do";

    /// <summary>
    /// The status an asset has, from its details and whether it has its deliverable. One saved before
    /// assets had a status is delivered once it has its deliverable, and to do until then. That's
    /// only ever worked out, never saved for it (#129).
    /// </summary>
    public static string Of(AssetDetails details, bool hasDeliverable) =>
        details.Status is { } status && All.Any(each => each.Id == status) ? status : hasDeliverable ? Delivered : ToDo;
}

/// <summary>
/// A task someone made, in a stage of a project: what's to be done, with notes, a day to have it done
/// by, a milestone and the card it's about, if it has them. Ticked off by hand. Order is its place
/// among its milestone's. Evidence is what shows the work, such as a screenshot, and Handoff where
/// the last conversation on it left off. Uses is what it works on that another task at the same time
/// mustn't: a tool by its name (such as the game's engine), or anything else by a name of the
/// project's own, such as "save files" or "src/net". Tasks with none in common can run at once (#94).
/// </summary>
public sealed record ProjectTask(string Stage, string Title, string? Notes = null, string? Due = null, bool Done = false, string? Milestone = null, double Order = 0, string? Card = null, TaskEvidence[]? Evidence = null, HandoffNote? Handoff = null,
    string[]? Uses = null);

/// <summary>
/// A milestone in a stage: what it's for, what has to be true for it to be done, notes about it, and
/// where the last conversation on it left off.
/// </summary>
public sealed record Milestone(string Stage, string Name, string? Goal = null, string? DoneWhen = null, double Order = 0, string? Notes = null, HandoffNote? Handoff = null);

/// <summary>
/// Something that shows a task's work: a picture, kept with the project's document pictures so every
/// PC sees it, or a file, by its path (inside the project's folder when it can be, which travels with
/// the repo). At is when it was given, as an ISO time.
/// </summary>
public sealed record TaskEvidence(string At, string? Picture = null, string? Path = null);

/// <summary>
/// Where a conversation left off: its state, what's open, the decisions made and the next step, for
/// the next conversation to start from. From says who wrote it: the conversation's title, or Agent
/// Orange when the agent couldn't, such as when a usage limit stopped it.
/// </summary>
public sealed record HandoffNote(string Text, string At, string? From = null);

/// <summary>
/// A work slice's review page, kept beside its milestone or task and named as it is: what an agent
/// gathered for the person to judge (what the slice did, its pictures, short clips and compare
/// renders, the decisions it made and what it didn't check), and the person's answer: Verdict is
/// null while it waits for them, then <see cref="Accepted"/> or <see cref="ChangesAsked"/>. Writing
/// it again sets it waiting again and keeps the comments.
/// </summary>
public sealed record SliceReview(string Stage, string? Summary, ReviewShot[]? Shots, string[]? Decisions, string[]? NotChecked, string At, string? From = null,
    string? Verdict = null, string? VerdictAt = null, ReviewComment[]? Comments = null)
{
    public const string Accepted = "accepted";
    public const string ChangesAsked = "changes";
}

/// <summary>
/// One thing on a review page to look at: a picture, a short clip, or a compare (the picture beside
/// the one before it, such as the reference or the last render). Pictures are kept with the
/// project's document pictures, so every PC sees them; a clip by its path. Settings is what it was
/// taken at, such as quality, shadows, resolution and camera, as a picture judged at settings that
/// draw no shadows can't show a lighting bug.
/// </summary>
public sealed record ReviewShot(string Kind, string Caption, string Settings, string? Picture = null, string? Path = null, string? BeforePicture = null, string? BeforePath = null)
{
    public const string PictureKind = "picture";
    public const string ClipKind = "clip";
    public const string CompareKind = "compare";
}

/// <summary>Something said on a review page, when, and by whom: the person, or an agent's conversation.</summary>
public sealed record ReviewComment(string Text, string At, string Who);

/// <summary>
/// The game's technical targets, such as its frame rate and platforms: settings of the game rather
/// than design to lay out on a board. Each is written as the person likes, and empty until decided.
/// </summary>
public sealed record GameSettings(
    string Platforms = "",
    string FrameRate = "",
    string Resolution = "",
    string MinimumHardware = "",
    string Online = "",
    string Players = "",
    string Input = "",
    string Languages = "",
    string SessionLength = "")
{
    /// <summary>Each setting's name, and what it's set to.</summary>
    public IEnumerable<(string Name, string Value)> Named() =>
    [
        ("Platforms", Platforms),
        ("Target frame rate", FrameRate),
        ("Target resolution", Resolution),
        ("Minimum hardware", MinimumHardware),
        ("Online", Online),
        ("Players", Players),
        ("Input", Input),
        ("Languages", Languages),
        ("Session length", SessionLength),
    ];
}

/// <summary>
/// The file that makes an asset delivered: where it is in the project's folder, which goes to other
/// PCs with the project's repo, and what it was when it was given, so a changed file can be told apart.
/// Only a person gives it, never an agent.
/// </summary>
public sealed record AssetDeliverable(string Path, long Size, string Sha256, DateTimeOffset At);

/// <summary>One of the tags a project's assets can be given. Made, renamed and deleted only in the tag editor.</summary>
public sealed record AssetTag(string Id, string Name);

public sealed record Project(string Id, string Name, string Engine, string EngineVersion, string GameType, string RepoUrl, DateTimeOffset CreatedAt)
{
    public string EngineLabel => EngineVersion.Length > 0 ? $"{Engine} {EngineVersion}" : Engine;

    public string Summary => GameType == "Other" ? EngineLabel : $"{EngineLabel} · {GameType}";
}

/// <summary>
/// ChangedAt is when this copy was made, in milliseconds. Resend means it's only being sent again
/// because a server lost its data, so it mustn't replace anything newer.
/// </summary>
/// <summary>An agent using a skill: when, which, who it's from, where, by which kind of login, and how (by name, or by reading its file).</summary>
public sealed record SkillUse(DateTimeOffset At, string Skill, string From, string ProjectId, string ConversationId, string Provider, string How);

public sealed record SyncChange(string Collection, string Id, string Data, bool Deleted, long ChangedAt = 0, bool Resend = false);

/// <summary>
/// This PC's own database, so the app works without the server. Everything that
/// syncs is a record of JSON text in a named collection, so new kinds of data
/// and changed shapes don't need database changes. Saving a record also queues
/// it to be sent to the server.
/// </summary>
public sealed class LocalDatabase
{
    private const string ProjectsCollection = "projects";
    private const string SettingsCollection = "settings";
    private const string ImagesCollection = "project_images";
    private const string EnginesCollection = "project_engines";
    private const string GameSettingsCollection = "game_settings";
    private const string TasksCollection = "tasks";
    private const string DocumentsCollection = "documents";
    private const string DocumentPicturesCollection = "document_pictures";
    private const string MilestonesCollection = "milestones";
    // A milestone's or task's review page, named as it is.
    private const string ReviewsCollection = "reviews";

    // Edits to a project, one record per field, so two PCs changing different things both
    // count. The project's own record is only written to create or delete it, so an edit made
    // offline can't bring back a project that was deleted meanwhile.
    private const string FieldsCollection = "project_fields";
    private const string NameField = "name";
    private const string EngineField = "engine";
    private const string GameTypeField = "gameType";
    private const string RepoUrlField = "repoUrl";
    // A project's boards. Each node and link is named after its project, then a colon, like its fields and images.
    public const string NodesCollection = "nodes";
    public const string NodeLinksCollection = "node_links";
    // An Image node's picture, named as its node is, and kept apart so moving the node doesn't send it again.
    public const string NodeImagesCollection = "node_images";
    // A project's stages, each a record of its own named after the project, then a colon.
    private const string StagesCollection = "project_stages";
    // All that's deleted with a project.
    // The cards on a project's card pages, and each one's picture, named as its card is.
    private const string CardsCollection = "cards";
    private const string CardImagesCollection = "card_images";
    // An asset card's details, named as its card is, and apart from it so they and its name and order can change on two PCs at once.
    private const string AssetDetailsCollection = "asset_details";
    // The tags a project's assets can have, in every stage, each a record named after its project, then a colon.
    private const string AssetTagsCollection = "asset_tags";
    // Each asset's deliverable, named as its card is.
    private const string AssetDeliverablesCollection = "asset_deliverables";
    // Each asset's last check, which Agent Orange ran on its file, named as its card is.
    private const string AssetChecksCollection = "asset_checks";
    private static readonly string[] BoardCollections = [NodesCollection, NodeLinksCollection, NodeImagesCollection, StagesCollection, CardsCollection, CardImagesCollection, AssetDetailsCollection, AssetTagsCollection, AssetDeliverablesCollection, AssetChecksCollection];

    /// <summary>Everything in a collection that belongs to one project, deleted ones left out.</summary>
    public List<(string Id, string Data)> ListProjectRecords(string collection, string projectId)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id, data FROM records WHERE collection = $collection AND deleted = 0 AND substr(id, 1, $length) = $prefix";
        command.Parameters.AddWithValue("$collection", collection);
        command.Parameters.AddWithValue("$prefix", $"{projectId}:");
        command.Parameters.AddWithValue("$length", projectId.Length + 1);

        var found = new List<(string, string)>();
        using var reader = command.ExecuteReader();
        while (reader.Read()) found.Add((reader.GetString(0), reader.GetString(1)));
        return found;
    }

    private void DeleteBoards(string projectId)
    {
        foreach (var collection in BoardCollections)
        {
            foreach (var (id, _) in ListProjectRecords(collection, projectId)) SaveRecord(collection, id, "", deleted: true);
        }
    }

    private const string StageField = "stage";
    private static readonly string[] ProjectFields = [NameField, EngineField, GameTypeField, RepoUrlField, StageField];

    // What a project has until its stages are changed.
    private static readonly string[] FirstStages = ["Alpha", "Beta", "Demo", "Production"];
    public const int LongestStageName = 24;

    private sealed record StageData(string Name, double Order);

    /// <summary>
    /// A project's stages, in order. They work like branches that live only here: everything on a
    /// project's boards belongs to one stage, and one stage can be copied over another.
    /// </summary>
    public List<Stage> ProjectStages(string projectId)
    {
        var stages = new List<Stage>();
        foreach (var (id, data) in ListProjectRecords(StagesCollection, projectId))
        {
            try
            {
                if (JsonSerializer.Deserialize<StageData>(data, JsonOptions) is { Name.Length: > 0 } saved) stages.Add(new Stage(id[(projectId.Length + 1)..], saved.Name, saved.Order));
            }
            catch (JsonException)
            {
                // It arrived from another PC and can't be read, so it's left out.
            }
        }
        if (stages.Count == 0) return [.. FirstStages.Select((name, at) => new Stage(name.ToLowerInvariant(), name, at))];
        return [.. stages.OrderBy(stage => stage.Order).ThenBy(stage => stage.Id, StringComparer.Ordinal)];
    }

    private void SaveStage(string projectId, Stage stage) =>
        SaveRecord(StagesCollection, $"{projectId}:{stage.Id}", JsonSerializer.Serialize(new StageData(stage.Name, stage.Order), JsonOptions));

    // The first ones aren't saved until something about them changes. Two PCs doing this at once save the same.
    private void KeepFirstStages(string projectId)
    {
        if (ListProjectRecords(StagesCollection, projectId).Count > 0) return;
        foreach (var stage in ProjectStages(projectId)) SaveStage(projectId, stage);
    }

    /// <summary>The id of the stage a project is at. One that's never been set is at the first.</summary>
    public string ProjectStage(string projectId)
    {
        var stages = ProjectStages(projectId);
        var saved = GetRecord(FieldsCollection, FieldId(projectId, StageField));
        // Before stages had ids, its name was saved.
        return (stages.FirstOrDefault(stage => stage.Id == saved) ?? stages.FirstOrDefault(stage => string.Equals(stage.Name, saved, StringComparison.OrdinalIgnoreCase)) ?? stages[0]).Id;
    }

    public void SetProjectStage(string projectId, string stageId) => SaveRecord(FieldsCollection, FieldId(projectId, StageField), stageId);

    /// <summary>What's wrong with a name for a stage, or null when it can be used.</summary>
    public string? StageNameProblem(string projectId, string name, string? renaming = null) =>
        name.Length == 0 ? "Give it a name."
        : name.Length > LongestStageName ? $"Keep the name to {LongestStageName} letters."
        : ProjectStages(projectId).Any(stage => stage.Id != renaming && string.Equals(stage.Name, name, StringComparison.OrdinalIgnoreCase)) ? "There's already a stage with that name."
        : null;

    /// <summary>Adds a stage after the others, empty or as a copy of another, and returns its id.</summary>
    public string AddStage(string projectId, string name, string? copyOf = null)
    {
        KeepFirstStages(projectId);
        var id = Guid.NewGuid().ToString("N")[..8];
        SaveStage(projectId, new Stage(id, name, ProjectStages(projectId).Max(stage => stage.Order) + 1));
        if (copyOf is not null) CopyStage(projectId, copyOf, id);
        return id;
    }

    public void RenameStage(string projectId, string stageId, string name)
    {
        KeepFirstStages(projectId);
        if (ProjectStages(projectId).FirstOrDefault(stage => stage.Id == stageId) is { } stage) SaveStage(projectId, stage with { Name = name });
    }

    /// <summary>Removes a stage and everything in it. The last one can't be removed.</summary>
    public void DeleteStage(string projectId, string stageId)
    {
        KeepFirstStages(projectId);
        var current = ProjectStage(projectId);
        var left = ProjectStages(projectId).Where(stage => stage.Id != stageId).ToList();
        if (left.Count == 0) return;

        DeleteStageContents(projectId, stageId);
        SaveRecord(StagesCollection, $"{projectId}:{stageId}", "", deleted: true);
        if (current == stageId) SetProjectStage(projectId, left[0].Id);
    }

    /// <summary>What a board is called in its records: its stage, then the part of the project it's for.</summary>
    public static string BoardKey(string stageId, string part) => $"{stageId}/{part}";

    // A node's or link's record with its board changed from one stage to another, or null when it isn't in the first.
    private static JsonObject? Restaged(string data, string from, string to)
    {
        try
        {
            if (JsonNode.Parse(data) is JsonObject record && record["board"]?.GetValue<string>() is { } board && board.StartsWith(from, StringComparison.Ordinal))
            {
                record["board"] = to + board[from.Length..];
                return record;
            }
        }
        catch (Exception error) when (error is JsonException or InvalidOperationException or FormatException)
        {
            // It arrived from another PC and can't be read.
        }
        return null;
    }

    private void DeleteStageContents(string projectId, string stageId)
    {
        var stage = stageId + "/";
        DeleteBoards(projectId, stage);
        foreach (var (id, data) in ListProjectRecords(CardsCollection, projectId))
        {
            if (Restaged(data, stage, stage) is null) continue;
            SaveRecord(CardsCollection, id, "", deleted: true);
            DeleteCardExtras(id);
        }
    }

    // Every node and link on the boards whose names start this way, and the nodes' pictures.
    private void DeleteBoards(string projectId, string namedFrom)
    {
        foreach (var (id, data) in ListProjectRecords(NodesCollection, projectId))
        {
            if (Restaged(data, namedFrom, namedFrom) is null) continue;
            SaveRecord(NodesCollection, id, "", deleted: true);
            if (!string.IsNullOrEmpty(GetRecord(NodeImagesCollection, id))) SaveRecord(NodeImagesCollection, id, "", deleted: true);
        }
        foreach (var (id, data) in ListProjectRecords(NodeLinksCollection, projectId))
        {
            if (Restaged(data, namedFrom, namedFrom) is not null) SaveRecord(NodeLinksCollection, id, "", deleted: true);
        }
    }

    /// <summary>Makes one stage a copy of another. What was in it is deleted, and the other is left as it was.</summary>
    public void CopyStage(string projectId, string fromId, string toId)
    {
        if (fromId == toId) return;
        DeleteStageContents(projectId, toId);

        // Every copy is a record of its own, so changing one stage afterwards never changes the other.
        var (from, to) = (fromId + "/", toId + "/");

        // Cards first, as the boards of their own are named after them.
        var cardCopies = new Dictionary<string, string>();
        foreach (var (id, data) in ListProjectRecords(CardsCollection, projectId))
        {
            if (Restaged(data, from, to) is not { } copy) continue;
            var copyId = $"{projectId}:{Guid.NewGuid():N}";
            cardCopies[NameInBoard(id)] = NameInBoard(copyId);
            SaveRecord(CardsCollection, copyId, copy.ToJsonString());
            if (GetRecord(CardImagesCollection, id) is { Length: > 0 } picture) SaveRecord(CardImagesCollection, copyId, picture);
        }

        // What points at a card points at its copy, in the stage it was copied to.
        string? CopiedCard(string? cardId) => cardId is not null && cardCopies.TryGetValue(NameInBoard(cardId), out var copied) ? $"{projectId}:{copied}" : null;
        foreach (var (id, copyId) in cardCopies.Select(pair => ($"{projectId}:{pair.Key}", $"{projectId}:{pair.Value}")))
        {
            if (GetRecord(AssetDeliverablesCollection, id) is { Length: > 0 } deliverable) SaveRecord(AssetDeliverablesCollection, copyId, deliverable);
            if (GetRecord(AssetDetailsCollection, id) is not { Length: > 0 }) continue;
            var details = GetAssetDetails(id);
            SetAssetDetails(copyId, details with { Owner = CopiedCard(details.Owner) });
        }

        // A card's own board is its stage, its page, then the card.
        void FollowCard(JsonObject record)
        {
            if (record["board"]?.GetValue<string>().Split('/') is [var stage, var part, var card] && cardCopies.TryGetValue(card, out var copied)) record["board"] = $"{stage}/{part}/{copied}";
        }

        var copies = new Dictionary<string, string>();
        foreach (var (id, data) in ListProjectRecords(NodesCollection, projectId))
        {
            if (Restaged(data, from, to) is not { } copy) continue;
            FollowCard(copy);
            if (copy["card"] is JsonValue pointed && pointed.TryGetValue<string>(out var cardId)) copy["card"] = CopiedCard(cardId);
            var copyId = $"{projectId}:{Guid.NewGuid():N}";
            copies[id] = copyId;
            SaveRecord(NodesCollection, copyId, copy.ToJsonString());
            if (GetRecord(NodeImagesCollection, id) is { Length: > 0 } picture) SaveRecord(NodeImagesCollection, copyId, picture);
        }
        foreach (var (_, data) in ListProjectRecords(NodeLinksCollection, projectId))
        {
            if (Restaged(data, from, to) is not { } copy) continue;
            try
            {
                if (copy["from"]?.GetValue<string>() is not { } start || copy["to"]?.GetValue<string>() is not { } end) continue;
                if (!copies.TryGetValue(start, out var copiedStart) || !copies.TryGetValue(end, out var copiedEnd)) continue;
                FollowCard(copy);
                copy["from"] = copiedStart;
                copy["to"] = copiedEnd;
                SaveRecord(NodeLinksCollection, $"{projectId}:{Guid.NewGuid():N}", copy.ToJsonString());
            }
            catch (Exception error) when (error is InvalidOperationException or FormatException)
            {
                // Not a link that can be read.
            }
        }
    }

    // Cards

    public const int LongestCardName = 60;

    private sealed record CardData(string Board, string Name, double Order);

    // A card's id is its project, a colon, then this, which is what its own board is named after.
    private static string NameInBoard(string cardId) => cardId[(cardId.IndexOf(':') + 1)..];

    /// <summary>What a card's own board is called in its records.</summary>
    public static string CardBoardKey(BoardCard card) => $"{card.Board}/{NameInBoard(card.Id)}";

    /// <summary>The cards on one page of one stage, in the order they were put in.</summary>
    public List<BoardCard> ListCards(string projectId, string stageId, string part)
    {
        var board = BoardKey(stageId, part);
        var cards = new List<BoardCard>();
        foreach (var (id, data) in ListProjectRecords(CardsCollection, projectId))
        {
            try
            {
                if (JsonSerializer.Deserialize<CardData>(data, JsonOptions) is { } saved && saved.Board == board) cards.Add(new BoardCard(id, saved.Board, saved.Name ?? "", saved.Order));
            }
            catch (JsonException)
            {
                // It arrived from another PC and can't be read, so it's left out.
            }
        }
        return [.. cards.OrderBy(card => card.Order).ThenBy(card => card.Id, StringComparer.Ordinal)];
    }

    private void SaveCard(BoardCard card) =>
        SaveRecord(CardsCollection, card.Id, JsonSerializer.Serialize(new CardData(card.Board, card.Name, card.Order), JsonOptions));

    /// <summary>Adds a card after the others on its page.</summary>
    public BoardCard AddCard(string projectId, string stageId, string part, string name)
    {
        var last = ListCards(projectId, stageId, part).Select(card => card.Order).DefaultIfEmpty(-1).Max();
        var card = new BoardCard($"{projectId}:{Guid.NewGuid():N}", BoardKey(stageId, part), name, last + 1);
        SaveCard(card);
        return card;
    }

    public void RenameCard(BoardCard card, string name) => SaveCard(card with { Name = name });

    /// <summary>Saves the order a page's cards were dragged into. Only the ones that moved are saved.</summary>
    public void SaveCardOrder(IReadOnlyList<BoardCard> inOrder)
    {
        for (var at = 0; at < inOrder.Count; at++)
        {
            if (inOrder[at].Order != at) SaveCard(inOrder[at] with { Order = at });
        }
    }

    /// <summary>Removes a card, its picture and everything on its own board.</summary>
    public void DeleteCard(string projectId, BoardCard card)
    {
        DeleteBoards(projectId, CardBoardKey(card));

        // Its document, and the pictures in it, which nothing else uses.
        if (GetDocument(projectId, CardBoardKey(card)) is { } document)
        {
            foreach (System.Text.RegularExpressions.Match picture in System.Text.RegularExpressions.Regex.Matches(document, @"\]\(picture:([^)\s]+)\)"))
            {
                SaveRecord(DocumentPicturesCollection, picture.Groups[1].Value, "", deleted: true);
            }
            SaveRecord(DocumentsCollection, $"{projectId}:{CardBoardKey(card)}", "", deleted: true);
        }
        SaveRecord(CardsCollection, card.Id, "", deleted: true);
        DeleteCardExtras(card.Id);
    }

    // What's kept apart from a card, named as it is.
    private void DeleteCardExtras(string cardId)
    {
        foreach (var collection in new[] { CardImagesCollection, AssetDetailsCollection, AssetDeliverablesCollection, AssetChecksCollection })
        {
            if (!string.IsNullOrEmpty(GetRecord(collection, cardId))) SaveRecord(collection, cardId, "", deleted: true);
        }
    }

    public AssetDetails GetAssetDetails(string cardId)
    {
        if (GetRecord(AssetDetailsCollection, cardId) is not { Length: > 0 } stored) return new AssetDetails();
        try
        {
            return JsonSerializer.Deserialize<AssetDetails>(stored, JsonOptions) ?? new AssetDetails();
        }
        catch (JsonException)
        {
            return new AssetDetails(); // It arrived from another PC and can't be read.
        }
    }

    public void SetAssetDetails(string cardId, AssetDetails details) =>
        SaveRecord(AssetDetailsCollection, cardId, JsonSerializer.Serialize(details, JsonOptions));

    // Read at once for a whole page, rather than a card at a time, which on a page of hundreds of
    // cards is hundreds of reads.

    /// <summary>Every card in a stage, on every page, by the page it's on (such as assets), each page's in order.</summary>
    public Dictionary<string, List<BoardCard>> ListStageCards(string projectId, string stageId)
    {
        var pages = new Dictionary<string, List<BoardCard>>();
        foreach (var (id, saved) in ReadAll<CardData>(CardsCollection, projectId))
        {
            if (saved.Board is not { } board || !board.StartsWith(stageId + "/", StringComparison.Ordinal)) continue;
            var part = board[(stageId.Length + 1)..];
            if (!pages.TryGetValue(part, out var cards)) pages[part] = cards = [];
            cards.Add(new BoardCard(id, board, saved.Name ?? "", saved.Order));
        }
        foreach (var part in pages.Keys.ToList()) pages[part] = [.. pages[part].OrderBy(card => card.Order).ThenBy(card => card.Id, StringComparer.Ordinal)];
        return pages;
    }

    /// <summary>Every asset's details in a project, by its card.</summary>
    public Dictionary<string, AssetDetails> ListAssetDetails(string projectId) =>
        ReadAll<AssetDetails>(AssetDetailsCollection, projectId).ToDictionary(each => each.Id, each => each.Data);

    /// <summary>The assets in a project that have their deliverable.</summary>
    public HashSet<string> DeliveredAssets(string projectId) =>
        [.. ReadAll<AssetDeliverable>(AssetDeliverablesCollection, projectId).Where(each => each.Data.Path is { Length: > 0 }).Select(each => each.Id)];

    /// <summary>When each card's picture last changed, by card, so a picture is only read again once it has.</summary>
    public Dictionary<string, long> CardImageVersions(string projectId)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id, changed_at FROM records WHERE collection = $collection AND deleted = 0 AND data <> '' AND substr(id, 1, $length) = $prefix";
        command.Parameters.AddWithValue("$collection", CardImagesCollection);
        command.Parameters.AddWithValue("$prefix", $"{projectId}:");
        command.Parameters.AddWithValue("$length", projectId.Length + 1);
        var found = new Dictionary<string, long>();
        using var reader = command.ExecuteReader();
        while (reader.Read()) found[reader.GetString(0)] = reader.GetInt64(1);
        return found;
    }

    /// <summary>When one card's picture last changed, or null when it has none.</summary>
    public long? CardImageVersion(string cardId)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT changed_at FROM records WHERE collection = $collection AND id = $id AND deleted = 0 AND data <> ''";
        command.Parameters.AddWithValue("$collection", CardImagesCollection);
        command.Parameters.AddWithValue("$id", cardId);
        return command.ExecuteScalar() is long version ? version : null;
    }

    public GameSettings GetGameSettings(string projectId)
    {
        if (GetRecord(GameSettingsCollection, projectId) is not { Length: > 0 } stored) return new GameSettings();
        try
        {
            return JsonSerializer.Deserialize<GameSettings>(stored, JsonOptions) ?? new GameSettings();
        }
        catch (JsonException)
        {
            return new GameSettings(); // It arrived from another PC and can't be read.
        }
    }

    /// <summary>
    /// The document of a card, or of a part of the project such as its overview, in Markdown: its
    /// main view, as a board is hard to read once it holds a lot. Null when it has none yet.
    /// </summary>
    public string? GetDocument(string projectId, string boardKey) => GetRecord(DocumentsCollection, $"{projectId}:{boardKey}");

    public void SetDocument(string projectId, string boardKey, string markdown) => SaveRecord(DocumentsCollection, $"{projectId}:{boardKey}", markdown);

    /// <summary>Every document in the project, by the board it's for.</summary>
    public List<(string BoardKey, string Markdown)> ListDocuments(string projectId) =>
        [.. ListProjectRecords(DocumentsCollection, projectId).Select(each => (each.Id[(projectId.Length + 1)..], each.Data))];

    /// <summary>A picture in a document, as stored: base64. Kept apart so the document stays readable text.</summary>
    public string? GetDocumentPicture(string id) => GetRecord(DocumentPicturesCollection, id);

    public string AddDocumentPicture(string projectId, byte[] picture)
    {
        var id = $"{projectId}:{Guid.NewGuid():N}";
        SaveRecord(DocumentPicturesCollection, id, Convert.ToBase64String(picture));
        return id;
    }

    /// <summary>The tasks people made in a stage, each with its id, in their order.</summary>
    public List<(string Id, ProjectTask Task)> ListTasks(string projectId, string stage) =>
        [.. ReadAll<ProjectTask>(TasksCollection, projectId).Where(each => each.Data.Stage == stage).OrderBy(each => each.Data.Order).ThenBy(each => each.Data.Title, StringComparer.CurrentCultureIgnoreCase).Select(each => (each.Id, each.Data))];

    /// <summary>Adds one when it has no id yet, and returns its id.</summary>
    public string SaveTask(string projectId, string? id, ProjectTask task)
    {
        id ??= $"{projectId}:{Guid.NewGuid():N}";
        SaveRecord(TasksCollection, id, JsonSerializer.Serialize(task, JsonOptions));
        return id;
    }

    /// <summary>With the pictures given as its evidence, which nothing else shows.</summary>
    public void DeleteTask(string id)
    {
        if (GetRecord(TasksCollection, id) is { Length: > 0 } stored)
        {
            try
            {
                foreach (var picture in JsonSerializer.Deserialize<ProjectTask>(stored, JsonOptions)?.Evidence?.Select(each => each.Picture).OfType<string>() ?? [])
                    SaveRecord(DocumentPicturesCollection, picture, "", deleted: true);
            }
            catch (JsonException)
            {
                // It arrived from another PC and can't be read, so its pictures stay.
            }
        }
        SaveRecord(TasksCollection, id, "", deleted: true);
        DeleteReview(id);
    }

    /// <summary>The review page of a milestone or task, by its id, or null when it has none.</summary>
    public SliceReview? GetReview(string sliceId)
    {
        if (GetRecord(ReviewsCollection, sliceId) is not { Length: > 0 } stored) return null;
        try
        {
            return JsonSerializer.Deserialize<SliceReview>(stored, JsonOptions);
        }
        catch (JsonException)
        {
            return null; // It arrived from another PC and can't be read.
        }
    }

    public void SaveReview(string sliceId, SliceReview review) => SaveRecord(ReviewsCollection, sliceId, JsonSerializer.Serialize(review, JsonOptions));

    /// <summary>The review pages of a stage's milestones and tasks, by the id of each one's slice.</summary>
    public Dictionary<string, SliceReview> ListReviews(string projectId, string stage) =>
        ReadAll<SliceReview>(ReviewsCollection, projectId).Where(each => each.Data.Stage == stage).ToDictionary(each => each.Id, each => each.Data);

    /// <summary>With the pictures on it, which nothing else shows.</summary>
    public void DeleteReview(string sliceId)
    {
        if (GetReview(sliceId) is not { } review) return;
        foreach (var picture in ReviewPictures(review)) SaveRecord(DocumentPicturesCollection, picture, "", deleted: true);
        SaveRecord(ReviewsCollection, sliceId, "", deleted: true);
    }

    /// <summary>Every picture a review page shows.</summary>
    public static IEnumerable<string> ReviewPictures(SliceReview review) =>
        (review.Shots ?? []).SelectMany(shot => new[] { shot.Picture, shot.BeforePicture }).OfType<string>();

    /// <summary>A picture kept as a task's evidence, which goes when it's taken off the task.</summary>
    public void DeleteDocumentPicture(string id) => SaveRecord(DocumentPicturesCollection, id, "", deleted: true);

    public List<(string Id, Milestone Milestone)> ListMilestones(string projectId, string stage) =>
        [.. ReadAll<Milestone>(MilestonesCollection, projectId).Where(each => each.Data.Stage == stage).OrderBy(each => each.Data.Order).Select(each => (each.Id, each.Data))];

    public string SaveMilestone(string projectId, string? id, Milestone milestone)
    {
        id ??= $"{projectId}:{Guid.NewGuid():N}";
        SaveRecord(MilestonesCollection, id, JsonSerializer.Serialize(milestone, JsonOptions));
        return id;
    }

    /// <summary>Its tasks stay, without a milestone.</summary>
    public void DeleteMilestone(string projectId, string id)
    {
        foreach (var (taskId, task) in ReadAll<ProjectTask>(TasksCollection, projectId).Where(each => each.Data.Milestone == id))
        {
            SaveTask(projectId, taskId, task with { Milestone = null });
        }
        SaveRecord(MilestonesCollection, id, "", deleted: true);
        DeleteReview(id);
    }

    // Records that arrive from another PC and can't be read are left out.
    private IEnumerable<(string Id, T Data)> ReadAll<T>(string collection, string projectId) where T : class
    {
        foreach (var (id, text) in ListProjectRecords(collection, projectId))
        {
            T? data = null;
            try
            {
                data = JsonSerializer.Deserialize<T>(text, JsonOptions);
            }
            catch (JsonException)
            {
            }
            if (data is not null) yield return (id, data);
        }
    }

    public void SetGameSettings(string projectId, GameSettings settings) =>
        SaveRecord(GameSettingsCollection, projectId, JsonSerializer.Serialize(settings, JsonOptions));

    /// <summary>An asset's deliverable, or null until a person gives it one.</summary>
    public AssetDeliverable? GetAssetDeliverable(string cardId)
    {
        if (GetRecord(AssetDeliverablesCollection, cardId) is not { Length: > 0 } stored) return null;
        try
        {
            return JsonSerializer.Deserialize<AssetDeliverable>(stored, JsonOptions) is { Path.Length: > 0 } given ? given : null;
        }
        catch (JsonException)
        {
            return null; // It arrived from another PC and can't be read.
        }
    }

    /// <summary>An asset's last check, or null when it hasn't had one.</summary>
    public AssetCheck? GetAssetCheck(string cardId)
    {
        if (GetRecord(AssetChecksCollection, cardId) is not { Length: > 0 } stored) return null;
        try
        {
            return JsonSerializer.Deserialize<AssetCheck>(stored, JsonOptions) is { Checks: not null } check ? check : null;
        }
        catch (JsonException)
        {
            return null; // It arrived from another PC and can't be read.
        }
    }

    public void SetAssetCheck(string cardId, AssetCheck check) =>
        SaveRecord(AssetChecksCollection, cardId, JsonSerializer.Serialize(check, JsonOptions));

    /// <summary>Every asset's last check in a project, by its card.</summary>
    public Dictionary<string, AssetCheck> ListAssetChecks(string projectId) =>
        ReadAll<AssetCheck>(AssetChecksCollection, projectId).Where(each => each.Data.Checks is not null).ToDictionary(each => each.Id, each => each.Data);

    public void SetAssetDeliverable(string cardId, AssetDeliverable? given) =>
        SaveRecord(AssetDeliverablesCollection, cardId, given is null ? "" : JsonSerializer.Serialize(given, JsonOptions), deleted: given is null);

    public const int LongestAssetTag = 32;
    private sealed record AssetTagData(string Name);

    /// <summary>A project's asset tags, by name.</summary>
    public List<AssetTag> ListAssetTags(string projectId)
    {
        var tags = new List<AssetTag>();
        foreach (var (id, data) in ListProjectRecords(AssetTagsCollection, projectId))
        {
            try
            {
                if (JsonSerializer.Deserialize<AssetTagData>(data, JsonOptions) is { Name.Length: > 0 } saved) tags.Add(new AssetTag(id, saved.Name));
            }
            catch (JsonException)
            {
                // It arrived from another PC and can't be read, so it's left out.
            }
        }
        return [.. tags.OrderBy(tag => tag.Name, StringComparer.CurrentCultureIgnoreCase)];
    }

    /// <summary>Why a tag can't be called this, or null when it can. Names are tidied first, and each is used once whatever its case.</summary>
    public string? AssetTagProblem(string projectId, string name, string? renaming = null)
    {
        if (name.Length == 0) return "Give it a name.";
        if (name.Length > LongestAssetTag) return $"A tag can be at most {LongestAssetTag} characters.";
        return ListAssetTags(projectId).Any(tag => tag.Id != renaming && string.Equals(tag.Name, name, StringComparison.CurrentCultureIgnoreCase)) ? "There's already a tag called that." : null;
    }

    public static string TidyTagName(string typed) => string.Join(' ', typed.Split((char[]?)null, StringSplitOptions.RemoveEmptyEntries));

    public AssetTag AddAssetTag(string projectId, string name)
    {
        var tag = new AssetTag($"{projectId}:{Guid.NewGuid():N}", name);
        SaveRecord(AssetTagsCollection, tag.Id, JsonSerializer.Serialize(new AssetTagData(name), JsonOptions));
        return tag;
    }

    public void RenameAssetTag(AssetTag tag, string name) => SaveRecord(AssetTagsCollection, tag.Id, JsonSerializer.Serialize(new AssetTagData(name), JsonOptions));

    // Assets that had it keep its id, which no longer names a tag, so nothing they're saved with changes.
    public void DeleteAssetTag(AssetTag tag) => SaveRecord(AssetTagsCollection, tag.Id, "", deleted: true);

    /// <summary>A card's picture as it's stored, which is as text, or null when it has none.</summary>
    public string? GetCardImage(string cardId) => GetRecord(CardImagesCollection, cardId) is { Length: > 0 } stored ? stored : null;

    public void SetCardImage(string cardId, byte[]? image) =>
        SaveRecord(CardImagesCollection, cardId, image is null ? "" : Convert.ToBase64String(image), deleted: image is null);

    /// <summary>How many nodes are on each of a project's boards.</summary>
    public Dictionary<string, int> CountNodesByBoard(string projectId)
    {
        var counts = new Dictionary<string, int>();
        foreach (var (_, data) in ListProjectRecords(NodesCollection, projectId))
        {
            try
            {
                if (JsonNode.Parse(data) is JsonObject record && record["board"]?.GetValue<string>() is { } board) counts[board] = counts.GetValueOrDefault(board) + 1;
            }
            catch (Exception error) when (error is JsonException or InvalidOperationException or FormatException)
            {
                // It arrived from another PC and can't be read.
            }
        }
        return counts;
    }

    /// <summary>
    /// Boards made before stages were kept apart say only which part of the project they're for.
    /// They become the boards of the stage the project is at, which is where they were being seen.
    /// </summary>
    public void GiveBoardsAStage(string projectId)
    {
        string? stage = null;
        foreach (var collection in new[] { NodesCollection, NodeLinksCollection })
        {
            foreach (var (id, data) in ListProjectRecords(collection, projectId))
            {
                try
                {
                    if (JsonNode.Parse(data) is not JsonObject record || record["board"]?.GetValue<string>() is not { } board || board.Contains('/')) continue;
                    stage ??= ProjectStage(projectId);
                    record["board"] = BoardKey(stage, board);
                    SaveRecord(collection, id, record.ToJsonString());
                }
                catch (Exception error) when (error is JsonException or InvalidOperationException or FormatException)
                {
                    // It arrived from another PC and can't be read.
                }
            }
        }
    }

    private const string ProjectOrderRecord = "project_order";
    private const string UnknownChoice = "Other";

    private sealed record ProjectData(string Name, DateTimeOffset CreatedAt, string? Engine = null, string? RepoUrl = null, string? GameType = null);

    // Its own record, because PCs read this by themselves, with no one editing anything. If it
    // were part of the project, a PC with an old copy would republish all of it. It names its
    // engine, so a version never shows beside a different engine.
    private sealed record EngineRecord(string Engine, string Version);

    private static readonly JsonSerializerOptions JsonOptions = new(JsonSerializerDefaults.Web);

    private readonly string _connectionString;
    private readonly string _claimTurnName;
    // Count is how many of this window's operations hold it, as two can claim one target for the
    // same project, and the first to finish mustn't let it go under the other.
    private readonly Dictionary<string, (string Token, Mutex Alive, string ProjectId, int Count)> _holds = new(StringComparer.OrdinalIgnoreCase);

    private const int DamagedErrorCode = 11;
    private const int NotADatabaseErrorCode = 26;

    public static bool MeansDamaged(SqliteException error) => error.SqliteErrorCode is DamagedErrorCode or NotADatabaseErrorCode;

    /// <summary>Moves a damaged database out of the way, under a name that says so. Nothing is deleted, as it can still hold changes that hadn't synced.</summary>
    public static string SetAside(string databasePath)
    {
        SqliteConnection.ClearAllPools(); // The failed attempt can still be holding the file.
        var kept = $"{databasePath}.damaged-{DateTimeOffset.Now:yyyyMMdd-HHmmss}";
        File.Move(databasePath, kept);
        foreach (var part in new[] { "-journal", "-wal", "-shm" })
        {
            if (File.Exists(databasePath + part)) File.Move(databasePath + part, kept + part);
        }
        return kept;
    }

    public LocalDatabase(string databasePath)
    {
        Directory.CreateDirectory(Path.GetDirectoryName(databasePath)!);
        // Another window can have the database for a moment, so a command waits up to this long for its turn.
        _connectionString = new SqliteConnectionStringBuilder { DataSource = databasePath, DefaultTimeout = 30 }.ToString();
        _claimTurnName = $@"Local\AgentOrangeClaims-{Convert.ToHexString(SHA256.HashData(Encoding.UTF8.GetBytes(Path.GetFullPath(databasePath).ToLowerInvariant())))[..32]}";

        using var connection = Open();
        using (var check = connection.CreateCommand())
        {
            check.CommandText = "PRAGMA quick_check(1)";
            if (check.ExecuteScalar() as string is not "ok") throw new SqliteException("The database is damaged.", DamagedErrorCode);
        }

        Execute(connection, """
            CREATE TABLE IF NOT EXISTS records (
                collection TEXT NOT NULL,
                id TEXT NOT NULL,
                data TEXT NOT NULL,
                deleted INTEGER NOT NULL,
                PRIMARY KEY (collection, id)
            );
            CREATE TABLE IF NOT EXISTS outbox (
                collection TEXT NOT NULL,
                id TEXT NOT NULL,
                data TEXT NOT NULL,
                deleted INTEGER NOT NULL,
                PRIMARY KEY (collection, id)
            );
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """);
        AddColumn(connection, "records", "changed_at INTEGER NOT NULL DEFAULT 0");
        AddColumn(connection, "outbox", "changed_at INTEGER NOT NULL DEFAULT 0");
        AddColumn(connection, "outbox", "resend INTEGER NOT NULL DEFAULT 0");
        Execute(connection, """
            CREATE TABLE IF NOT EXISTS refused (collection TEXT NOT NULL, id TEXT NOT NULL, PRIMARY KEY (collection, id));
            CREATE INDEX IF NOT EXISTS records_changed_at ON records (changed_at);

            CREATE TABLE IF NOT EXISTS holds (token TEXT PRIMARY KEY, kind TEXT NOT NULL, target TEXT NOT NULL, project_id TEXT NOT NULL, project_name TEXT NOT NULL);

            CREATE TABLE IF NOT EXISTS skill_uses (at INTEGER NOT NULL, skill TEXT NOT NULL, source TEXT NOT NULL, project_id TEXT NOT NULL, conversation_id TEXT NOT NULL, provider TEXT NOT NULL, how TEXT NOT NULL);
            CREATE INDEX IF NOT EXISTS skill_uses_at ON skill_uses (at);

            CREATE TABLE IF NOT EXISTS revisions (name TEXT PRIMARY KEY, value INTEGER NOT NULL);
            INSERT OR IGNORE INTO revisions (name, value) VALUES ('records', 0);
            CREATE TRIGGER IF NOT EXISTS records_added AFTER INSERT ON records BEGIN UPDATE revisions SET value = value + 1 WHERE name = 'records'; END;
            CREATE TRIGGER IF NOT EXISTS records_changed AFTER UPDATE ON records BEGIN UPDATE revisions SET value = value + 1 WHERE name = 'records'; END;
            CREATE TRIGGER IF NOT EXISTS records_removed AFTER DELETE ON records BEGIN UPDATE revisions SET value = value + 1 WHERE name = 'records'; END;
            """);
        MoveFolderKeys(connection);
    }

    // Approvals and what a folder's been seen to share, kept under the path as it was written. One
    // already under the new key stays. Two old spellings of one folder keep whichever comes first,
    // which may not be the newer, and the worst of that is an approval being asked for again.
    private static void MoveFolderKeys(SqliteConnection connection)
    {
        var old = new List<(string Key, string Value)>();
        using (var read = connection.CreateCommand())
        {
            read.CommandText = "SELECT key, value FROM settings WHERE key LIKE 'folder_settings_allowed:%' OR key LIKE 'folder_shares_repo:%'";
            using var reader = read.ExecuteReader();
            while (reader.Read()) old.Add((reader.GetString(0), reader.GetString(1)));
        }

        foreach (var (key, value) in old)
        {
            // An approval for finishing a download names the folder, then what it's for.
            var split = key.IndexOf(':');
            var rest = key[(split + 1)..];
            var forFinishing = rest.EndsWith("|finish", StringComparison.Ordinal);
            var moved = $"{key[..split]}:{SameFolderKey(forFinishing ? rest[..^"|finish".Length] : rest)}{(forFinishing ? "|finish" : "")}";
            if (moved == key) continue;

            using var move = connection.CreateCommand();
            move.CommandText = "INSERT OR IGNORE INTO settings (key, value) VALUES ($moved, $value); DELETE FROM settings WHERE key = $key";
            move.Parameters.AddWithValue("$moved", moved);
            move.Parameters.AddWithValue("$value", value);
            move.Parameters.AddWithValue("$key", key);
            move.ExecuteNonQuery();
        }
    }

    public List<Project> ListProjects()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id, data FROM records WHERE collection = $collection AND deleted = 0";
        command.Parameters.AddWithValue("$collection", ProjectsCollection);

        var engines = ReadEngineRecords(connection);
        var enginesHere = ReadEnginesHere(connection);
        var fields = ReadProjectFields(connection);
        var projects = new List<Project>();
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            // Records arrive from other PCs, so one bad record must not stop the app.
            ProjectData? data;
            try
            {
                data = JsonSerializer.Deserialize<ProjectData>(reader.GetString(1), JsonOptions);
            }
            catch (JsonException error)
            {
                AppLog.Write($"Skipped an unreadable project: {error.Message}");
                continue;
            }
            if (data?.Name is null) continue;

            var id = reader.GetString(0);
            string Latest(string field, string? original) => fields.GetValueOrDefault((id, field)) ?? original ?? "";

            var engine = Latest(EngineField, data.Engine ?? UnknownChoice);

            // What this PC's own copy says comes first, as other PCs can be on other branches.
            var version = enginesHere.TryGetValue(id, out var here) && here.Engine == engine ? here.Version
                : engines.TryGetValue(id, out var found) && found.Engine == engine ? found.Version
                : "";

            projects.Add(new Project(
                id,
                Latest(NameField, data.Name),
                engine,
                version,
                Latest(GameTypeField, data.GameType ?? UnknownChoice),
                Latest(RepoUrlField, data.RepoUrl),
                data.CreatedAt));
        }

        // Projects the saved order doesn't mention yet, such as new ones, go first.
        var order = ProjectOrder();
        return projects
            .OrderBy(project => order.IndexOf(project.Id) is var index and >= 0 ? index : -1)
            .ThenByDescending(project => project.CreatedAt)
            .ToList();
    }

    public string CreateProject(string name, string engine, string gameType, string repoUrl)
    {
        var id = Guid.NewGuid().ToString();
        var data = new ProjectData(name, DateTimeOffset.UtcNow, engine, repoUrl, gameType);
        SaveRecord(ProjectsCollection, id, JsonSerializer.Serialize(data, JsonOptions));
        return id;
    }

    /// <summary>
    /// Saves only what's changed, made to the project as it is now, as another window or a sync can
    /// have changed the rest since it was last read. A project that's been deleted stays deleted.
    /// </summary>
    public void UpdateProject(string projectId, Func<Project, Project> change)
    {
        if (ListProjects().FirstOrDefault(current => current.Id == projectId) is not { } current) return;
        var project = change(current);

        void Save(string field, string before, string after)
        {
            if (before != after) SaveRecord(FieldsCollection, FieldId(project.Id, field), after);
        }
        Save(NameField, current.Name, project.Name);
        Save(EngineField, current.Engine, project.Engine);
        Save(GameTypeField, current.GameType, project.GameType);
        Save(RepoUrlField, current.RepoUrl, project.RepoUrl);
    }

    private static string FieldId(string projectId, string field) => $"{projectId}:{field}";

    private static Dictionary<(string ProjectId, string Field), string> ReadProjectFields(SqliteConnection connection)
    {
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id, data FROM records WHERE collection = $collection AND deleted = 0";
        command.Parameters.AddWithValue("$collection", FieldsCollection);

        var fields = new Dictionary<(string, string), string>();
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            var id = reader.GetString(0);
            var split = id.LastIndexOf(':');
            if (split > 0) fields[(id[..split], id[(split + 1)..])] = reader.GetString(1);
        }
        return fields;
    }

    /// <summary>
    /// What the project's own files say on this PC, which it shows for itself. PCs without a copy
    /// see the newest any PC has found, so two PCs on different branches don't keep overwriting
    /// each other's answer.
    /// </summary>
    public void SetEngineVersion(string projectId, string engine, string version)
    {
        SetSetting(EngineHereKey(projectId), JsonSerializer.Serialize(new EngineRecord(engine, version), JsonOptions));

        var synced = GetRecord(EnginesCollection, projectId) is { Length: > 0 } stored ? ParseEngineRecord(stored) : null;
        if (synced is null || synced.Engine != engine || IsNewerVersion(version, synced.Version))
        {
            SaveRecord(EnginesCollection, projectId, JsonSerializer.Serialize(new EngineRecord(engine, version), JsonOptions));
        }
    }

    /// <summary>
    /// The project moved to a different repo, whose engine version can be lower, and the synced one
    /// only ever goes up. A rename is the same repo, and keeps it.
    /// </summary>
    public void StartEngineVersionOver(string projectId)
    {
        if (GetRecord(EnginesCollection, projectId) is not null) SaveRecord(EnginesCollection, projectId, "", deleted: true);
        ForgetEngineVersionHere(projectId);
    }

    /// <summary>True if there was one to forget.</summary>
    public bool ForgetEngineVersionHere(string projectId)
    {
        if (string.IsNullOrEmpty(GetSetting(EngineHereKey(projectId)))) return false;
        SetSetting(EngineHereKey(projectId), "");
        return true;
    }

    private static string EngineHereKey(string projectId) => $"engine_here:{projectId}";

    private static EngineRecord? ParseEngineRecord(string text)
    {
        try
        {
            return JsonSerializer.Deserialize<EngineRecord>(text, JsonOptions) is { Engine: not null, Version: not null } record ? record : null;
        }
        catch (JsonException error)
        {
            AppLog.Write($"Skipped an unreadable engine version: {error.Message}");
            return null;
        }
    }

    // A version with no numbers, like a custom build, can't be said to be newer than a real one.
    private static bool IsNewerVersion(string version, string than)
    {
        if (than.Length == 0) return version.Length > 0;
        if (ReadVersion(version) is not { } a) return false;

        // A project that's moved off a custom build to a real version shouldn't stay stuck on it.
        return ReadVersion(than) is not { } b || a.CompareTo(b) > 0;
    }

    private static (Version Numbers, int Stage, int Release)? ReadVersion(string text)
    {
        var parts = VersionParts.Match(text);
        if (!parts.Success) return null;

        var numbers = parts.Groups[1].Value;
        if (!Version.TryParse(numbers.Contains('.') ? numbers : $"{numbers}.0", out var parsed)) return null;
        var version = new Version(parsed.Major, parsed.Minor, Math.Max(parsed.Build, 0), Math.Max(parsed.Revision, 0)); // So 5.3 and 5.3.0 are the same.

        var release = 0;
        if (parts.Groups[3].Success && !int.TryParse(parts.Groups[3].Value, out release)) return null;
        return (version, parts.Groups[2].Value switch { "x" => -1, "a" => 0, "b" => 1, "p" => 3, _ => 2 }, release);
    }

    private static readonly Regex VersionParts = new(@"^(\d+(?:\.\d+){0,3})(?:([xabfp])(\d+)(?:c\d+)?)?$", RegexOptions.CultureInvariant);

    private static Dictionary<string, EngineRecord> ReadEnginesHere(SqliteConnection connection)
    {
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT key, value FROM settings WHERE key LIKE 'engine_here:%' AND value <> ''";

        var engines = new Dictionary<string, EngineRecord>();
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            if (ParseEngineRecord(reader.GetString(1)) is { } record) engines[reader.GetString(0)["engine_here:".Length..]] = record;
        }
        return engines;
    }

    private static Dictionary<string, EngineRecord> ReadEngineRecords(SqliteConnection connection)
    {
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id, data FROM records WHERE collection = $collection AND deleted = 0";
        command.Parameters.AddWithValue("$collection", EnginesCollection);

        var engines = new Dictionary<string, EngineRecord>();
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            if (ParseEngineRecord(reader.GetString(1)) is { } record) engines[reader.GetString(0)] = record;
        }
        return engines;
    }

    /// <summary>Removes a project from every PC. Its folder and repo are left alone.</summary>
    public void DeleteProject(string projectId)
    {
        SaveRecord(ProjectsCollection, projectId, "{}", deleted: true);
        foreach (var kind in Enum.GetValues<ProjectImageKind>()) SetProjectImage(projectId, kind, null);
        SaveRecord(EnginesCollection, projectId, "", deleted: true);
        foreach (var field in ProjectFields)
        {
            if (GetRecord(FieldsCollection, FieldId(projectId, field)) is not null) SaveRecord(FieldsCollection, FieldId(projectId, field), "", deleted: true);
        }
        DeleteBoards(projectId);

        // The library's order stays as it is. Nobody reordered anything, so saving it would look like
        // a newer choice than one made on another PC, and a project that's gone is ignored in it.
        SetProjectFolder(projectId, "");
        SetSetting($"project_verified:{projectId}", "");
        SetSetting($"project_created_here:{projectId}", "");
    }

    /// <summary>
    /// A project deleted on another PC leaves things behind here: its folder link, and any
    /// image that was on its way when it was deleted, which would stay on the server forever.
    /// </summary>
    /// Given what just arrived, only the projects it's about, as nothing's changed for the rest.
    public void CleanUpDeletedProjects(IEnumerable<SyncChange>? arrived = null)
    {
        var deleted = DeletedProjectIds();
        if (arrived is not null) deleted.IntersectWith(arrived.Select(ProjectIdOf).OfType<string>());
        foreach (var projectId in deleted)
        {
            foreach (var kind in Enum.GetValues<ProjectImageKind>())
            {
                if (GetRecord(ImagesCollection, ImageId(projectId, kind)) is not null) SetProjectImage(projectId, kind, null);
            }
            if (GetRecord(EnginesCollection, projectId) is not null) SaveRecord(EnginesCollection, projectId, "", deleted: true);
            if (GetRecord(GameSettingsCollection, projectId) is not null) SaveRecord(GameSettingsCollection, projectId, "", deleted: true);

            // An edit made elsewhere can still arrive after the delete, which wins.
            foreach (var field in ProjectFields)
            {
                if (GetRecord(FieldsCollection, FieldId(projectId, field)) is not null) SaveRecord(FieldsCollection, FieldId(projectId, field), "", deleted: true);
            }
            DeleteBoards(projectId);
            if (GetProjectFolder(projectId) is not null) SetProjectFolder(projectId, "");
            if (!string.IsNullOrEmpty(GetSetting($"project_verified:{projectId}"))) SetSetting($"project_verified:{projectId}", "");
            if (!string.IsNullOrEmpty(GetSetting($"project_created_here:{projectId}"))) SetSetting($"project_created_here:{projectId}", "");
        }
    }

    private const string FolderHold = "folder";
    private const string RepoHold = "repo";
    private static readonly TimeSpan LongestClaimWait = TimeSpan.FromSeconds(30);

    /// <summary>
    /// Holds a folder for a project until ReleaseFolder, once it's linked or that's given up on.
    /// One claim runs at a time across every window, so two can't both find it free. Returns the
    /// project that already has it, in which case nothing is held.
    /// </summary>
    public async Task<Project?> ClaimFolderAsync(string folder, Project claimant)
    {
        // Read from the disk before the turn every window shares, as a drive that's stopped answering
        // would otherwise hold up everyone's claims, whatever folder they're for.
        var looked = await LookAtFoldersAsync(folder);
        return await ClaimAsync(FolderHold, folder, claimant, () => FolderOwner(folder, claimant.Id, looked));
    }

    public void ReleaseFolder(string folder) => Release(FolderHold, folder);

    /// <summary>Hands this window's hold on a folder to another project, such as one the wizard just made.</summary>
    public void TransferFolderHold(string folder, Project to)
    {
        string token;
        lock (_holds)
        {
            if (!_holds.TryGetValue(HoldKey(FolderHold, folder), out var held)) return;
            _holds[HoldKey(FolderHold, folder)] = held with { ProjectId = to.Id };
            token = held.Token;
        }

        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "UPDATE holds SET project_id = $id, project_name = $name WHERE token = $token";
        command.Parameters.AddWithValue("$id", to.Id);
        command.Parameters.AddWithValue("$name", to.Name);
        command.Parameters.AddWithValue("$token", token);
        command.ExecuteNonQuery();
    }

    /// <summary>The same for a repo, until ReleaseRepo, once the project says it uses it.</summary>
    public Task<Project?> ClaimRepoAsync(string url, Project claimant) =>
        ClaimAsync(RepoHold, url, claimant, () => RepoOwner(url, claimant.Id));

    public void ReleaseRepo(string url) => Release(RepoHold, url);

    /// <summary>
    /// A folder can only be one project, so this finds who already has it, by any path. A folder
    /// inside or around another project's counts too, since their repos and engine files would mix.
    /// </summary>
    public async Task<Project?> ProjectUsingFolderAsync(string folder, string? exceptProjectId = null)
    {
        var looked = await LookAtFoldersAsync(folder);
        return await Task.Run(() => FolderOwner(folder, exceptProjectId, looked));
    }

    private static readonly TimeSpan LongestFolderLook = TimeSpan.FromSeconds(3);

    // The folder and every linked one, each with its own time limit. One that doesn't answer in
    // time is compared by its path alone. It's on a drive that isn't working, and can't be cloned into.
    private async Task<Dictionary<string, FolderIdentity.Looked>> LookAtFoldersAsync(string folder)
    {
        var paths = await Task.Run(() => ListProjects().Select(project => GetProjectFolder(project.Id)).OfType<string>()
            .Concat(LiveHolds(FolderHold, null, true).Select(hold => hold.Target)).Append(folder)
            .Distinct(StringComparer.OrdinalIgnoreCase).ToList());
        var looks = paths.Select(async path =>
        {
            var look = Task.Run(() => FolderIdentity.Look(path));
            try
            {
                return (path, await look.WaitAsync(LongestFolderLook));
            }
            catch (TimeoutException)
            {
                AppLog.Write("A project's folder took too long to answer, so it was only compared by its path.");
                return (path, FolderIdentity.ByText(path));
            }
        });
        return (await Task.WhenAll(looks)).ToDictionary(pair => pair.path, pair => pair.Item2, StringComparer.OrdinalIgnoreCase);
    }

    private Project? FolderOwner(string folder, string? exceptProjectId, Dictionary<string, FolderIdentity.Looked> looked)
    {
        var linked = ListProjects()
            .Where(project => project.Id != exceptProjectId)
            .Select(project => (Project: project, Folder: GetProjectFolder(project.Id)))
            .Where(link => link.Folder is not null)
            .Concat(LiveHolds(FolderHold, exceptProjectId, true).Select(hold => (Project: hold.Holder, Folder: (string?)hold.Target)))
            .ToList();

        // One linked since the look above is read now, as it can't have been read before.
        FolderIdentity.Looked LookedAt(string path) => looked.TryGetValue(path, out var known) ? known : looked[path] = FolderIdentity.Look(path);
        var chosen = LookedAt(folder);
        return linked.FirstOrDefault(link => FolderIdentity.Overlap(chosen, LookedAt(link.Folder!))).Project;
    }

    private Project? RepoOwner(string url, string? exceptProjectId) =>
        ListProjects().FirstOrDefault(project => project.Id != exceptProjectId && GitTools.SameRepo(project.RepoUrl, url))
        ?? LiveHolds(RepoHold, exceptProjectId, false).FirstOrDefault(hold => GitTools.SameRepo(hold.Target, url)).Holder;

    private Task<Project?> ClaimAsync(string kind, string target, Project claimant, Func<Project?> findOwner) => Task.Run(() =>
    {
        using var turn = TakeClaimTurn();
        if (turn is null) return TurnNotAvailable;

        var owner = findOwner();
        if (owner is null) Hold(kind, target, claimant);
        return owner;
    });

    private static readonly Project AnotherWindow = new("", "Another window of the app", "", "", "", "", DateTimeOffset.MinValue);
    private static readonly Project TurnNotAvailable = new("", "", "", "", "", "", DateTimeOffset.MinValue);

    /// <summary>What a refused claim should say, as not getting a turn doesn't mean anyone has it.</summary>
    public static string RefusalFor(Project owner, string taken) =>
        ReferenceEquals(owner, TurnNotAvailable) ? "Another window of the app is busy with a slow folder, so this couldn't go ahead. Try again in a moment." : taken;

    public static bool MeansNoTurn(Project owner) => ReferenceEquals(owner, TurnNotAvailable);

    /// <summary>Already held by this window for this project, so nothing needs waiting for.</summary>
    public bool IsHoldingFolder(string folder, string projectId)
    {
        lock (_holds) return _holds.TryGetValue(HoldKey(FolderHold, folder), out var held) && held.ProjectId == projectId;
    }

    // Null if it can't be had in that time, and then the claim is refused, as two windows could
    // otherwise both find the same place free.
    private ClaimTurn? TakeClaimTurn()
    {
        var giveUpAt = DateTimeOffset.UtcNow + LongestClaimWait;
        while (true)
        {
            try
            {
                var turn = new Mutex(false, _claimTurnName);
                try
                {
                    if (turn.WaitOne(LongestClaimWait)) return new ClaimTurn(turn);
                }
                catch (AbandonedMutexException)
                {
                    return new ClaimTurn(turn); // A window closed partway through, and it's this one's now.
                }
                turn.Dispose();
                return null;
            }
            catch (UnauthorizedAccessException)
            {
                // A window running as administrator is taking its turn, which only lasts a moment.
                if (DateTimeOffset.UtcNow > giveUpAt) return null;
                Thread.Sleep(200);
            }
        }
    }

    private sealed class ClaimTurn(Mutex turn) : IDisposable
    {
        public void Dispose()
        {
            turn.ReleaseMutex();
            turn.Dispose();
        }
    }

    private static string HoldHandleName(string token) => $@"Local\AgentOrangeHold-{token}";

    // Each has a handle that only stays while its window does, so one left by a window that's gone
    // can be told apart, and doesn't hold anything up.
    private void Hold(string kind, string target, Project claimant)
    {
        // A claim only gets here if nothing else has it, so one this window has is for this project.
        lock (_holds)
        {
            if (_holds.TryGetValue(HoldKey(kind, target), out var already) && already.ProjectId == claimant.Id)
            {
                _holds[HoldKey(kind, target)] = already with { Count = already.Count + 1 };
                return;
            }
        }
        Release(kind, target, all: true);

        var token = Guid.NewGuid().ToString("N");
        var alive = new Mutex(false, HoldHandleName(token));
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "INSERT INTO holds (token, kind, target, project_id, project_name) VALUES ($token, $kind, $target, $id, $name)";
        command.Parameters.AddWithValue("$token", token);
        command.Parameters.AddWithValue("$kind", kind);
        command.Parameters.AddWithValue("$target", target);
        command.Parameters.AddWithValue("$id", claimant.Id);
        command.Parameters.AddWithValue("$name", claimant.Name);
        command.ExecuteNonQuery();
        lock (_holds) _holds[HoldKey(kind, target)] = (token, alive, claimant.Id, 1);
    }

    private void Release(string kind, string target, bool all = false)
    {
        (string Token, Mutex Alive, string ProjectId, int Count) held;
        lock (_holds)
        {
            if (!_holds.TryGetValue(HoldKey(kind, target), out held)) return;
            if (!all && held.Count > 1)
            {
                _holds[HoldKey(kind, target)] = held with { Count = held.Count - 1 };
                return;
            }
            _holds.Remove(HoldKey(kind, target));
        }
        held.Alive.Dispose();

        try
        {
            RemoveHold(held.Token);
        }
        catch (SqliteException error)
        {
            AppLog.Write($"Couldn't clear a hold, which clears itself next time it's looked at: {error.Message}");
        }
    }

    private void RemoveHold(string token)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "DELETE FROM holds WHERE token = $token";
        command.Parameters.AddWithValue("$token", token);
        command.ExecuteNonQuery();
    }

    // A window's own holds for that project never count. Its other windows' do if asked, as two
    // windows saving one repo to one project is harmless, and two cloning into one folder isn't.
    private List<(string Target, Project Holder)> LiveHolds(string kind, string? exceptProjectId, bool otherWindowsCount)
    {
        var found = new List<(string Token, string Target, string Id, string Name)>();
        using (var connection = Open())
        using (var command = connection.CreateCommand())
        {
            command.CommandText = "SELECT token, target, project_id, project_name FROM holds WHERE kind = $kind";
            command.Parameters.AddWithValue("$kind", kind);
            using var reader = command.ExecuteReader();
            while (reader.Read()) found.Add((reader.GetString(0), reader.GetString(1), reader.GetString(2), reader.GetString(3)));
        }

        var live = new List<(string Target, Project Holder)>();
        foreach (var hold in found)
        {
            if (!HoldIsAlive(hold.Token))
            {
                RemoveHold(hold.Token);
                continue;
            }
            if (hold.Id != exceptProjectId) live.Add((hold.Target, new Project(hold.Id, hold.Name, "", "", "", "", DateTimeOffset.UtcNow)));
            else if (otherWindowsCount && !IsThisWindows(hold.Token)) live.Add((hold.Target, AnotherWindow));
        }
        return live;
    }

    private bool IsThisWindows(string token)
    {
        lock (_holds) return _holds.Values.Any(held => held.Token == token);
    }

    private static bool HoldIsAlive(string token)
    {
        try
        {
            if (!Mutex.TryOpenExisting(HoldHandleName(token), out var hold)) return false;
            hold.Dispose();
            return true;
        }
        catch (UnauthorizedAccessException)
        {
            return true; // There is one, and it belongs to a window running as administrator.
        }
    }

    /// <summary>Projects this PC hasn't received yet keep their place in line, behind these.</summary>
    public void SaveProjectOrder(IEnumerable<string> projectIds)
    {
        var order = projectIds.ToList();
        order.AddRange(ProjectOrder().Except(order));

        // Ones this PC hasn't received yet stay in it, and ones it knows are gone don't.
        var gone = DeletedProjectIds();
        SaveRecord(SettingsCollection, ProjectOrderRecord, JsonSerializer.Serialize(order.Where(id => !gone.Contains(id)), JsonOptions));
    }

    // Project ids have no colons, and what belongs to one is named after it, then a colon.
    private static string? ProjectIdOf(SyncChange change) => change.Collection switch
    {
        ProjectsCollection or EnginesCollection or GameSettingsCollection => change.Id,
        FieldsCollection or ImagesCollection or NodesCollection or NodeLinksCollection or NodeImagesCollection or StagesCollection or CardsCollection or CardImagesCollection or AssetDetailsCollection or AssetTagsCollection or AssetDeliverablesCollection or AssetChecksCollection or TasksCollection or MilestonesCollection or ReviewsCollection or DocumentsCollection or DocumentPicturesCollection => change.Id.Split(':')[0],
        _ => null,
    };

    private HashSet<string> DeletedProjectIds()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT id FROM records WHERE collection = $collection AND deleted = 1";
        command.Parameters.AddWithValue("$collection", ProjectsCollection);
        var deleted = new HashSet<string>();
        using var reader = command.ExecuteReader();
        while (reader.Read()) deleted.Add(reader.GetString(0));
        return deleted;
    }

    private List<string> ProjectOrder()
    {
        var stored = GetRecord(SettingsCollection, ProjectOrderRecord);
        if (string.IsNullOrEmpty(stored)) return [];
        try
        {
            return JsonSerializer.Deserialize<List<string>>(stored, JsonOptions) ?? [];
        }
        catch (JsonException error)
        {
            AppLog.Write($"Skipped an unreadable project order: {error.Message}");
            return [];
        }
    }

    /// <summary>Changes whenever a synced record, or this PC's folder or engine version for a project, does, including from another window of the app.</summary>
    public string RecordsSignature()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT (SELECT value FROM revisions WHERE name = 'records') || ':' || COALESCE((SELECT group_concat(value, '|') FROM settings WHERE key LIKE 'project_folder:%' OR key LIKE 'engine_here:%'), '')";
        return command.ExecuteScalar() as string ?? "";
    }

    /// <summary>
    /// Says one PC is the same PC at each of a server's addresses, so it's one device there. Not
    /// a login: it gets nothing without the pairing key, and the server only keeps a hash of it.
    /// </summary>
    public string InstallId()
    {
        const string setting = "install_id";
        if (GetSetting(setting) is { Length: > 0 } known) return known;
        var id = Guid.NewGuid().ToString("N");
        SetSetting(setting, id);
        return id;
    }

    /// <summary>A server's data started over, and its other addresses are still that same server.</summary>
    public void ReplaceEpoch(string old, string latest)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "UPDATE settings SET value = $latest WHERE key LIKE 'sync_epoch:%' AND value = $old";
        command.Parameters.AddWithValue("$latest", latest);
        command.Parameters.AddWithValue("$old", old);
        command.ExecuteNonQuery();
    }

    /// <summary>Every server address this PC has been paired with, whichever it's using now.</summary>
    public List<string> AddressesWithLogin()
    {
        const string prefix = "device_token:";
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT key FROM settings WHERE key LIKE 'device_token:%' AND value <> ''";
        var addresses = new List<string>();
        using var reader = command.ExecuteReader();
        while (reader.Read()) addresses.Add(reader.GetString(0)[prefix.Length..]);
        return addresses;
    }

    /// <summary>Folders differ between PCs, so they stay on this one and never sync.</summary>
    public string? GetProjectFolder(string projectId)
    {
        var folder = GetSetting($"project_folder:{projectId}");
        return string.IsNullOrEmpty(folder) ? null : folder;
    }

    public void SetProjectFolder(string projectId, string folder)
    {
        // A folder connected again later gets looked at again, including its own Git settings.
        if (GetProjectFolder(projectId) is { } old && SameFolderKey(old) != SameFolderKey(folder))
        {
            SetSetting(AllowedSettingsKey(old), "");
            SetSetting(AllowedSettingsKey(GitTools.FinishApprovalKey(old)), "");
            SetSetting(AllowedSettingsKey(GitTools.AgentsApprovalKey(old)), "");
            SetSetting(SharesRepoKey(old), "");
            SetSetting(EngineHereKey(projectId), "");
        }
        SetSetting($"project_folder:{projectId}", folder);
    }

    /// <summary>A clone whose large files or submodules may not all have arrived. By folder, as it may not be linked to anything yet.</summary>
    public bool DownloadIsUnfinished(string folder) => GetSetting(UnfinishedDownloadKey(folder)) == "1";

    public void SetDownloadUnfinished(string folder, bool unfinished) => SetSetting(UnfinishedDownloadKey(folder), unfinished ? "1" : "");

    /// <summary>What only a clone from this PC has in its folder, so it can be recognised after being moved.</summary>
    public bool IsUnfinishedNoteFromHere(string token) => GetSetting($"download_note:{token}") == "1";

    public void RememberUnfinishedNote(string token, bool unfinished) => SetSetting($"download_note:{token}", unfinished ? "1" : "");

    private static string UnfinishedDownloadKey(string folder) => $"download_unfinished:{SameFolderKey(folder)}";

    // Kept by folder, and cleared by setting them empty, which reads just the same as not there.
    private static readonly string[] FolderSettingPrefixes = ["folder_settings_allowed:", "folder_shares_repo:", "download_unfinished:"];

    /// <summary>
    /// What's kept for folders and clones is no use once it's cleared, or once its folder's gone.
    /// A folder is only taken to be gone from a fixed drive that's there, as one unplugged or on
    /// the network may come back. An unfinished clone's note stays while it's set, as the clone
    /// can have been moved anywhere.
    /// </summary>
    public void PruneFolderSettings()
    {
        using var connection = Open();
        var gone = new List<string>();
        using (var read = connection.CreateCommand())
        {
            read.CommandText = """
                SELECT key, value FROM settings WHERE key LIKE 'folder\_settings\_allowed:%' ESCAPE '\'
                    OR key LIKE 'folder\_shares\_repo:%' ESCAPE '\' OR key LIKE 'download\_unfinished:%' ESCAPE '\'
                    OR key LIKE 'download\_note:%' ESCAPE '\' OR key LIKE 'project\_verified:%' ESCAPE '\'
                    OR key LIKE 'project\_created\_here:%' ESCAPE '\' OR key LIKE 'engine\_here:%' ESCAPE '\'
                """;
            using var reader = read.ExecuteReader();
            while (reader.Read())
            {
                var (key, value) = (reader.GetString(0), reader.GetString(1));
                if (value.Length == 0) gone.Add(key);
                else if (FolderSettingPrefixes.FirstOrDefault(key.StartsWith) is { } prefix)
                {
                    var folder = key[prefix.Length..];
                    if (folder.EndsWith("|finish", StringComparison.Ordinal)) folder = folder[..^"|finish".Length];
                    if (folder.EndsWith("|agents", StringComparison.Ordinal)) folder = folder[..^"|agents".Length];
                    if (FolderIsGone(folder)) gone.Add(key);
                }
            }
        }

        using var transaction = connection.BeginTransaction();
        using var remove = connection.CreateCommand();
        remove.CommandText = "DELETE FROM settings WHERE key = $key";
        var parameter = remove.Parameters.Add("$key", SqliteType.Text);
        foreach (var key in gone)
        {
            parameter.Value = key;
            remove.ExecuteNonQuery();
        }
        transaction.Commit();
        if (gone.Count > 0) AppLog.Write($"Removed {gone.Count} settings kept for folders that are gone or were cleared.");
    }

    private static bool FolderIsGone(string folder)
    {
        try
        {
            if (!Path.IsPathFullyQualified(folder) || folder.StartsWith(@"\\", StringComparison.Ordinal)) return false;
            var root = Path.GetPathRoot(folder);
            return !string.IsNullOrEmpty(root) && new DriveInfo(root) is { DriveType: DriveType.Fixed, IsReady: true } && !Directory.Exists(folder);
        }
        catch (Exception error) when (error is ArgumentException or IOException or UnauthorizedAccessException)
        {
            return false;
        }
    }

    /// <summary>Whether this folder has been seen to share a commit with this repo, which stands until it's disconnected.</summary>
    public bool FolderSharesRepo(string folder, string repoKey) => GetSetting(SharesRepoKey(folder)) == repoKey;

    public void RememberFolderSharesRepo(string folder, string repoKey) => SetSetting(SharesRepoKey(folder), repoKey);

    /// <summary>The repo may be gone, and whatever's made at that address next is a different one.</summary>
    public void ForgetFolderSharesRepo(string folder) => SetSetting(SharesRepoKey(folder), "");

    private static string SharesRepoKey(string folder) => $"folder_shares_repo:{SameFolderKey(folder)}";

    private static string SameFolderKey(string folder)
    {
        try
        {
            return Path.TrimEndingDirectorySeparator(Path.GetFullPath(folder)).ToLowerInvariant();
        }
        catch (Exception error) when (error is ArgumentException or NotSupportedException or PathTooLongException)
        {
            return Path.TrimEndingDirectorySeparator(folder).ToLowerInvariant();
        }
    }

    private static string HoldKey(string kind, string target) => kind == FolderHold ? $"{kind}:{SameFolderKey(target)}" : $"{kind}:{target}";

    /// <summary>The fingerprint of a folder's own Git settings that the person has allowed on this PC.</summary>
    public string? AllowedFolderSettings(string folder) => GetSetting(AllowedSettingsKey(folder));

    public void AllowFolderSettings(string folder, string fingerprint) => SetSetting(AllowedSettingsKey(folder), fingerprint);

    private static string AllowedSettingsKey(string folder) => $"folder_settings_allowed:{SameFolderKey(folder)}";

    public byte[]? GetProjectImage(string projectId, ProjectImageKind kind)
    {
        var stored = GetRecord(ImagesCollection, ImageId(projectId, kind));
        if (string.IsNullOrEmpty(stored)) return null;
        try
        {
            return Convert.FromBase64String(stored);
        }
        catch (FormatException)
        {
            AppLog.Write("Skipped an unreadable project image.");
            return null;
        }
    }

    public void SetProjectImage(string projectId, ProjectImageKind kind, byte[]? image) =>
        SaveRecord(ImagesCollection, ImageId(projectId, kind), image is null ? "" : Convert.ToBase64String(image), deleted: image is null);

    private static string ImageId(string projectId, ProjectImageKind kind) => $"{projectId}:{kind}";

    public void SaveRecord(string collection, string id, string data, bool deleted = false)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();

        // Always later than what's being replaced, so a PC whose clock runs slow can't lose an edit
        // it made after seeing the one before it.
        long previous;
        using (var read = connection.CreateCommand())
        {
            read.CommandText = "SELECT changed_at FROM records WHERE collection = $collection AND id = $id";
            read.Parameters.AddWithValue("$collection", collection);
            read.Parameters.AddWithValue("$id", id);
            previous = read.ExecuteScalar() is long known ? known : 0;
        }
        var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();

        // Dated by a clock that was wrong, as it was refused for it. Nothing has to come after that,
        // and starting from it would get every edit from now on refused too.
        var wasBadTime = false;
        if (previous > now + DayMilliseconds)
        {
            using var refused = connection.CreateCommand();
            refused.CommandText = "SELECT 1 FROM refused WHERE collection = $collection AND id = $id";
            refused.Parameters.AddWithValue("$collection", collection);
            refused.Parameters.AddWithValue("$id", id);
            wasBadTime = refused.ExecuteScalar() is not null;
        }
        var change = new SyncChange(collection, id, data, deleted, wasBadTime ? now : Math.Max(now, previous + 1));
        Upsert(connection, "records", change);
        Upsert(connection, "outbox", change);

        // It's a new value now, and the server gets a fresh chance to take it.
        using (var forgive = connection.CreateCommand())
        {
            forgive.CommandText = "DELETE FROM refused WHERE collection = $collection AND id = $id";
            forgive.Parameters.AddWithValue("$collection", collection);
            forgive.Parameters.AddWithValue("$id", id);
            forgive.ExecuteNonQuery();
        }
        transaction.Commit();
    }

    public string? GetRecord(string collection, string id)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT data FROM records WHERE collection = $collection AND id = $id AND deleted = 0";
        command.Parameters.AddWithValue("$collection", collection);
        command.Parameters.AddWithValue("$id", id);
        return command.ExecuteScalar() as string;
    }

    private const long DayMilliseconds = 24 * 60 * 60 * 1000;

    /// <summary>Reads queued changes, stopping at a size the server accepts in one request.</summary>
    public List<SyncChange> ReadOutbox(int limit, int maxBytes)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT collection, id, data, deleted, changed_at, resend FROM outbox LIMIT $limit";
        command.Parameters.AddWithValue("$limit", limit);

        var changes = new List<SyncChange>();
        var total = 0;
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            var data = reader.GetString(2);
            var size = JsonEncodedText.Encode(data).EncodedUtf8Bytes.Length; // What it takes up once it's sent.
            if (changes.Count > 0 && total + size > maxBytes) break;
            total += size;
            changes.Add(new SyncChange(reader.GetString(0), reader.GetString(1), data, reader.GetInt64(3) != 0, reader.GetInt64(4), reader.GetInt64(5) != 0));
        }
        return changes;
    }

    public int CountOutbox()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT COUNT(*) FROM outbox";
        return Convert.ToInt32(command.ExecuteScalar());
    }

    /// <summary>Clears changes the server now has, unless they were edited again while sending.</summary>
    public void RemoveFromOutbox(IEnumerable<SyncChange> sent)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        foreach (var change in sent)
        {
            using var command = connection.CreateCommand();
            command.CommandText = """
                DELETE FROM outbox
                WHERE collection = $collection AND id = $id AND data = $data AND deleted = $deleted AND changed_at = $changedAt
                """;
            AddChange(command, change);
            command.ExecuteNonQuery();
            ForgiveRefused(connection, change);
        }
        transaction.Commit();
    }

    // The server has taken it, or something newer has replaced it, so it isn't only on this PC now.
    private static void ForgiveRefused(SqliteConnection connection, SyncChange change)
    {
        using var forgive = connection.CreateCommand();
        forgive.CommandText = "DELETE FROM refused WHERE collection = $collection AND id = $id";
        AddChange(forgive, change);
        forgive.ExecuteNonQuery();
    }

    /// <summary>The server won't take this, so it stops holding up everything behind it, and stays on this PC.</summary>
    public void SetAsideRefused(SyncChange change)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        using (var note = connection.CreateCommand())
        {
            note.CommandText = "INSERT OR REPLACE INTO refused (collection, id) VALUES ($collection, $id)";
            note.Parameters.AddWithValue("$collection", change.Collection);
            note.Parameters.AddWithValue("$id", change.Id);
            note.ExecuteNonQuery();
        }
        using (var remove = connection.CreateCommand())
        {
            remove.CommandText = "DELETE FROM outbox WHERE collection = $collection AND id = $id AND changed_at = $changedAt";
            AddChange(remove, change);
            remove.ExecuteNonQuery();
        }
        transaction.Commit();
    }

    /// <summary>
    /// A project's own record is only written when it's created or deleted, so no later edit would
    /// ever send that one again, and what stopped it may be sorted out by now, such as a clock
    /// that was wrong. One that's refused again just goes back to being set aside.
    /// </summary>
    public void RetryRefused()
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        var now = DateTimeOffset.UtcNow.ToUnixTimeMilliseconds();
        using var retry = connection.CreateCommand();
        retry.CommandText = """
            UPDATE records SET changed_at = $now
            WHERE changed_at > $latestRealTime AND EXISTS (SELECT 1 FROM refused WHERE refused.collection = records.collection AND refused.id = records.id);
            INSERT OR IGNORE INTO outbox (collection, id, data, deleted, changed_at, resend)
            SELECT records.collection, records.id, records.data, records.deleted, records.changed_at, 0
            FROM records JOIN refused ON refused.collection = records.collection AND refused.id = records.id;
            """;
        retry.Parameters.AddWithValue("$now", now);
        retry.Parameters.AddWithValue("$latestRealTime", now + DayMilliseconds);
        retry.ExecuteNonQuery();
        transaction.Commit();
    }

    public int CountRefused()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT COUNT(*) FROM refused";
        return Convert.ToInt32(command.ExecuteScalar());
    }

    /// <summary>Saves changes from the server. Local edits still waiting to be sent win for now.</summary>
    public int ApplyFromServer(IEnumerable<SyncChange> changes)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        var applied = 0;
        foreach (var change in changes)
        {
            if (KeepsHigherEngineVersion(connection, change)) continue;

            // A queued edit that's older would only be refused when it got there, and this copy
            // of it would then never be corrected. Something only being sent again gives way to
            // one that's just as new too.
            using (var superseded = connection.CreateCommand())
            {
                superseded.CommandText = """
                    DELETE FROM outbox
                    WHERE collection = $collection AND id = $id
                      AND (changed_at < $changedAt OR (resend = 1 AND changed_at = $changedAt))
                    """;
                AddChange(superseded, change);
                superseded.ExecuteNonQuery();
            }

            // The same value can arrive with a newer time, and the next edit here has to beat that.
            using (var sameValue = connection.CreateCommand())
            {
                sameValue.CommandText = """
                    UPDATE records SET changed_at = $changedAt
                    WHERE collection = $collection AND id = $id AND data = $data AND deleted = $deleted AND changed_at < $changedAt
                    """;
                AddChange(sameValue, change);
                sameValue.ExecuteNonQuery();
            }

            using var command = connection.CreateCommand();
            command.CommandText = """
                INSERT INTO records (collection, id, data, deleted, changed_at)
                SELECT $collection, $id, $data, $deleted, $changedAt
                WHERE NOT EXISTS (SELECT 1 FROM outbox WHERE collection = $collection AND id = $id)
                  AND NOT EXISTS (SELECT 1 FROM records WHERE collection = $collection AND id = $id AND data = $data AND deleted = $deleted)
                  AND NOT EXISTS (
                      SELECT 1 FROM refused
                      JOIN records ON records.collection = refused.collection AND records.id = refused.id
                      WHERE refused.collection = $collection AND refused.id = $id
                        AND records.changed_at > $changedAt AND records.changed_at <= $latestRealTime)
                ON CONFLICT (collection, id) DO UPDATE SET data = excluded.data, deleted = excluded.deleted, changed_at = excluded.changed_at
                """;
            AddChange(command, change);
            command.Parameters.AddWithValue("$latestRealTime", DateTimeOffset.UtcNow.ToUnixTimeMilliseconds() + DayMilliseconds);
            var changed = command.ExecuteNonQuery();
            if (changed > 0) ForgiveRefused(connection, change);
            applied += changed;
        }
        transaction.Commit();
        return applied;
    }

    // The synced version only goes up, but two PCs offline can each find a different one, and the
    // server goes by time. So one that's lower for the same engine doesn't land here, and this PC's
    // goes back out, which every PC then settles on.
    private static bool KeepsHigherEngineVersion(SqliteConnection connection, SyncChange change)
    {
        if (change.Collection != EnginesCollection || change.Deleted) return false;

        string? held;
        using (var read = connection.CreateCommand())
        {
            read.CommandText = "SELECT data FROM records WHERE collection = $collection AND id = $id AND deleted = 0";
            read.Parameters.AddWithValue("$collection", change.Collection);
            read.Parameters.AddWithValue("$id", change.Id);
            held = read.ExecuteScalar() as string;
        }
        if (string.IsNullOrEmpty(held) || ParseEngineRecord(held) is not { } ours || ParseEngineRecord(change.Data) is not { } theirs) return false;
        if (ours.Engine != theirs.Engine || !IsNewerVersion(ours.Version, theirs.Version)) return false;

        var changedAt = Math.Max(DateTimeOffset.UtcNow.ToUnixTimeMilliseconds(), change.ChangedAt + 1);
        using var resend = connection.CreateCommand();
        resend.CommandText = """
            UPDATE records SET changed_at = $changedAt WHERE collection = $collection AND id = $id;
            INSERT OR REPLACE INTO outbox (collection, id, data, deleted, changed_at, resend) VALUES ($collection, $id, $data, 0, $changedAt, 0);
            """;
        resend.Parameters.AddWithValue("$collection", change.Collection);
        resend.Parameters.AddWithValue("$id", change.Id);
        resend.Parameters.AddWithValue("$data", held);
        resend.Parameters.AddWithValue("$changedAt", changedAt);
        resend.ExecuteNonQuery();
        return true;
    }

    /// <summary>Queues everything, for the first sync with a server that may not have it.</summary>
    public void QueueAllRecords()
    {
        using var connection = Open();
        Execute(connection, ResendEverything);
    }

    // Real edits already waiting stay as they are, and go through as edits.
    private const string ResendEverything = """
        INSERT OR IGNORE INTO outbox (collection, id, data, deleted, changed_at, resend)
        SELECT collection, id, data, deleted, changed_at, 1 FROM records
        """;

    /// <summary>
    /// A server that lost its data gets everything sent again. All in one step, because
    /// if only the new epoch were saved, this would never be noticed again after a crash.
    /// </summary>
    public void StartOverWithServer(string epochSetting, string oldEpoch, string epoch, string cursorSetting)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        using (var others = connection.CreateCommand())
        {
            others.CommandText = "UPDATE settings SET value = $latest WHERE key LIKE 'sync_epoch:%' AND value = $old";
            others.Parameters.AddWithValue("$latest", epoch);
            others.Parameters.AddWithValue("$old", oldEpoch);
            others.ExecuteNonQuery();
        }
        Execute(connection, ResendEverything);
        WriteSetting(connection, epochSetting, epoch);
        WriteSetting(connection, cursorSetting, "0");
        transaction.Commit();
    }

    /// <summary>
    /// The server has removed deletes this PC never heard about, so anything here from the server
    /// may be something deleted since. This PC's own changes that haven't gone through stay, and
    /// everything else comes again from the server.
    /// </summary>
    public void ForgetWhatCameFromServer(string cursorSetting)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        Execute(connection, """
            DELETE FROM records WHERE NOT EXISTS (SELECT 1 FROM outbox WHERE outbox.collection = records.collection AND outbox.id = records.id)
                AND NOT EXISTS (SELECT 1 FROM refused WHERE refused.collection = records.collection AND refused.id = records.id)
            """);
        WriteSetting(connection, cursorSetting, "0");
        transaction.Commit();
    }

    /// <summary>
    /// Deletes are kept as long as the server keeps them, for devices that haven't heard yet, and
    /// then they're only taking up room. A day longer here, so the server's always gone first.
    /// </summary>
    public void RemoveOldDeletes()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = """
            DELETE FROM records WHERE deleted = 1 AND changed_at < $cutoff
                AND NOT EXISTS (SELECT 1 FROM outbox WHERE outbox.collection = records.collection AND outbox.id = records.id)
                AND NOT EXISTS (SELECT 1 FROM refused WHERE refused.collection = records.collection AND refused.id = records.id)
            """;
        command.Parameters.AddWithValue("$cutoff", DateTimeOffset.UtcNow.AddDays(-181).ToUnixTimeMilliseconds());
        command.ExecuteNonQuery();
    }

    public string? GetSetting(string key)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT value FROM settings WHERE key = $key";
        command.Parameters.AddWithValue("$key", key);
        return command.ExecuteScalar() as string;
    }

    /// <summary>Reads and writes a setting as one step, so another window's change to it can't be lost.</summary>
    public void ChangeSetting(string key, Func<string?, string> change)
    {
        using var connection = Open();
        using var transaction = connection.BeginTransaction();
        string? current;
        using (var read = connection.CreateCommand())
        {
            read.CommandText = "SELECT value FROM settings WHERE key = $key";
            read.Parameters.AddWithValue("$key", key);
            current = read.ExecuteScalar() as string;
        }
        WriteSetting(connection, key, change(current));
        transaction.Commit();
    }

    public void SetSetting(string key, string value)
    {
        using var connection = Open();
        WriteSetting(connection, key, value);
    }

    /// <summary>The keys of every setting that's set and starts with this.</summary>
    public List<string> SettingKeysStartingWith(string prefix)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT key FROM settings WHERE substr(key, 1, length($prefix)) = $prefix AND value <> ''";
        command.Parameters.AddWithValue("$prefix", prefix);
        var keys = new List<string>();
        using var reader = command.ExecuteReader();
        while (reader.Read()) keys.Add(reader.GetString(0));
        return keys;
    }

    public void RemoveSetting(string key)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "DELETE FROM settings WHERE key = $key";
        command.Parameters.AddWithValue("$key", key);
        command.ExecuteNonQuery();
    }

    private static void WriteSetting(SqliteConnection connection, string key, string value)
    {
        using var command = connection.CreateCommand();
        command.CommandText = """
            INSERT INTO settings (key, value) VALUES ($key, $value)
            ON CONFLICT (key) DO UPDATE SET value = excluded.value
            """;
        command.Parameters.AddWithValue("$key", key);
        command.Parameters.AddWithValue("$value", value);
        command.ExecuteNonQuery();
    }

    private static void Upsert(SqliteConnection connection, string table, SyncChange change)
    {
        using var command = connection.CreateCommand();
        var isNowAnEdit = table == "outbox" ? ", resend = 0" : "";
        command.CommandText = $"""
            INSERT INTO {table} (collection, id, data, deleted, changed_at) VALUES ($collection, $id, $data, $deleted, $changedAt)
            ON CONFLICT (collection, id) DO UPDATE SET data = excluded.data, deleted = excluded.deleted, changed_at = excluded.changed_at{isNowAnEdit}
            """;
        AddChange(command, change);
        command.ExecuteNonQuery();
    }

    private static void AddChange(SqliteCommand command, SyncChange change)
    {
        command.Parameters.AddWithValue("$collection", change.Collection);
        command.Parameters.AddWithValue("$id", change.Id);
        command.Parameters.AddWithValue("$data", change.Data);
        command.Parameters.AddWithValue("$deleted", change.Deleted ? 1 : 0);
        command.Parameters.AddWithValue("$changedAt", change.ChangedAt);
    }

    private static void AddColumn(SqliteConnection connection, string table, string column)
    {
        try
        {
            Execute(connection, $"ALTER TABLE {table} ADD COLUMN {column}");
        }
        catch (SqliteException error) when (error.Message.Contains("duplicate column", StringComparison.OrdinalIgnoreCase))
        {
            // Already there, from an earlier start.
        }
    }

    // Kept on this PC only: it's about how agents work here, not the game.
    public void AddSkillUse(SkillUse use)
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "INSERT INTO skill_uses (at, skill, source, project_id, conversation_id, provider, how) VALUES ($at, $skill, $source, $project, $conversation, $provider, $how)";
        command.Parameters.AddWithValue("$at", use.At.ToUnixTimeMilliseconds());
        command.Parameters.AddWithValue("$skill", use.Skill);
        command.Parameters.AddWithValue("$source", use.From);
        command.Parameters.AddWithValue("$project", use.ProjectId);
        command.Parameters.AddWithValue("$conversation", use.ConversationId);
        command.Parameters.AddWithValue("$provider", use.Provider);
        command.Parameters.AddWithValue("$how", use.How);
        command.ExecuteNonQuery();
    }

    /// <summary>Every skill use noted on this PC, newest first.</summary>
    public List<SkillUse> ListSkillUses()
    {
        using var connection = Open();
        using var command = connection.CreateCommand();
        command.CommandText = "SELECT at, skill, source, project_id, conversation_id, provider, how FROM skill_uses ORDER BY at DESC";
        var found = new List<SkillUse>();
        using var reader = command.ExecuteReader();
        while (reader.Read())
        {
            found.Add(new SkillUse(DateTimeOffset.FromUnixTimeMilliseconds(reader.GetInt64(0)).ToLocalTime(), reader.GetString(1), reader.GetString(2), reader.GetString(3), reader.GetString(4), reader.GetString(5), reader.GetString(6)));
        }
        return found;
    }

    private static void Execute(SqliteConnection connection, string sql)
    {
        using var command = connection.CreateCommand();
        command.CommandText = sql;
        command.ExecuteNonQuery();
    }

    private SqliteConnection Open()
    {
        var connection = new SqliteConnection(_connectionString);
        connection.Open();
        return connection;
    }
}
