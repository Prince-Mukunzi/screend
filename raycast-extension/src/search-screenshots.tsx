import {
  Action,
  ActionPanel,
  Icon,
  List,
  showToast,
  Toast,
  Clipboard,
} from "@raycast/api";
import { useState, useCallback } from "react";
import { useCachedPromise } from "@raycast/utils";
import { searchScreenshots, aiSearch } from "./lib/api";
import { CATEGORY_ICONS, formatTimeAgo, formatFileSize, type SearchResult } from "./lib/types";

export default function SearchScreenshots() {
  const [query, setQuery] = useState("");
  const [useAI, setUseAI] = useState(false);

  const searchFn = useCallback(
    async (q: string) => {
      if (!q || q.length < 2) return [];
      try {
        return useAI ? await aiSearch(q) : await searchScreenshots(q);
      } catch {
        return [];
      }
    },
    [useAI]
  );

  const { data, isLoading } = useCachedPromise(searchFn, [query], {
    keepPreviousData: true,
    throttle: true,
  });

  return (
    <List
      isLoading={isLoading}
      searchBarPlaceholder={useAI ? "AI semantic search..." : "Search screenshots..."}
      onSearchTextChange={setQuery}
      throttle
      searchBarAccessory={
        <List.Dropdown
          tooltip="Search Mode"
          onChange={(val) => setUseAI(val === "ai")}
        >
          <List.Dropdown.Item title="Text Search" value="text" />
          <List.Dropdown.Item title="AI Semantic Search" value="ai" />
        </List.Dropdown>
      }
    >
      {!query ? (
        <List.EmptyView
          icon={Icon.MagnifyingGlass}
          title="Search Your Screenshots"
          description={useAI ? "AI will expand your query semantically" : "Search by filename, OCR text, tags, or summary"}
        />
      ) : data?.length === 0 ? (
        <List.EmptyView icon={Icon.XMarkCircle} title="No Results" description={`No screenshots matching "${query}"`} />
      ) : (
        data?.map((r) => (
          <List.Item
            key={r.id}
            icon={CATEGORY_ICONS[r.category] || "📁"}
            title={r.renamed_name}
            subtitle={r.summary || ""}
            accessories={[
              { tag: { value: r.category } },
              { text: `${(r.score * 100).toFixed(0)}%` },
              { text: formatTimeAgo(r.created_at) },
            ]}
            actions={
              <ActionPanel>
                <Action.Open title="Open Screenshot" target={r.current_path} />
                <Action.ShowInFinder path={r.current_path} />
                <Action
                  title="Copy OCR Text"
                  icon={Icon.Clipboard}
                  shortcut={{ modifiers: ["cmd"], key: "c" }}
                  onAction={async () => {
                    if (r.ocr_text) {
                      await Clipboard.copy(r.ocr_text);
                      await showToast(Toast.Style.Success, "OCR text copied");
                    }
                  }}
                />
                <Action
                  title="Copy Summary"
                  icon={Icon.Text}
                  shortcut={{ modifiers: ["cmd", "shift"], key: "c" }}
                  onAction={async () => {
                    if (r.summary) {
                      await Clipboard.copy(r.summary);
                      await showToast(Toast.Style.Success, "Summary copied");
                    }
                  }}
                />
                <Action.CopyToClipboard title="Copy Path" content={r.current_path} />
              </ActionPanel>
            }
          />
        ))
      )}
    </List>
  );
}
