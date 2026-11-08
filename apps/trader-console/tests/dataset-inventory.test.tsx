/** Component contract: real inventory selection with published metadata fixtures; no API or quality assessment. */
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { DatasetInventory } from "../src/features/market-data/dataset-inventory";
import type { MarketDataset } from "../src/features/market-data/client";

const row = (symbol: string, overrides: Partial<MarketDataset> = {}): MarketDataset => ({
  symbol, asset_class: "stock", timeframe: "1Hour", source: "alpaca", bar_count: 4000,
  first_ts: "2023-12-01T00:00:00Z", last_ts: "2025-01-01T00:00:00Z", ...overrides,
});

describe("stored inventory selection", () => {
  it("shows exact series and intersects coverage while retaining selections across searches", async () => {
    const user = userEvent.setup(); const explore = vi.fn();
    render(<DatasetInventory datasets={[row("SPY"), row("QQQ", { first_ts: "2024-01-01T00:00:00Z" }), row("SPY", { timeframe: "1Min", source: "other" })]} complete onExplore={explore} />);
    expect(screen.getByRole("table", { name: "Available market data" })).toHaveTextContent("1Min");
    expect(screen.getByRole("table")).toHaveTextContent("other");
    await user.type(screen.getByRole("searchbox"), "SPY");
    await user.click(screen.getByLabelText("Select SPY (stock)"));
    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "QQQ");
    await user.click(screen.getByLabelText("Select QQQ (stock)"));
    expect(screen.getByText(/Overlapping coverage:/)).toHaveTextContent("2024-01-01 00:00:00 UTC → 2025-01-01 00:00:00 UTC");
    expect(screen.getByLabelText("Shared timeframe and source")).toHaveTextContent("1Hour · alpaca");
    expect(screen.getByLabelText("Shared timeframe and source")).not.toHaveTextContent("1Min");
    await user.click(screen.getByRole("button", { name: "Explore selected data" }));
    expect(explore).toHaveBeenCalledWith([row("SPY"), row("QQQ", { first_ts: "2024-01-01T00:00:00Z" })], "2024-01-01T00:00:00.000Z", "2025-01-01T00:00:00.000Z");
  });

  it.each([
    ["different sources", { source: "other" }, /No shared timeframe/],
    ["different asset classes", { asset_class: "crypto" }, /No shared timeframe/],
    ["different timeframes", { timeframe: "1Min" }, /No shared timeframe/],
    ["disjoint windows", { first_ts: "2026-01-01T00:00:00Z", last_ts: "2026-12-01T00:00:00Z" }, /no overlapping date window/],
    ["unknown bounds", { first_ts: null }, /Coverage bounds are unknown/],
  ] as const)("blocks an inferred scope for %s", async (_name, overrides, reason) => {
    const user = userEvent.setup();
    render(<DatasetInventory datasets={[row("SPY"), row("QQQ", overrides)]} complete onExplore={vi.fn()} />);
    await user.click(screen.getByLabelText("Select SPY (stock)"));
    await user.click(screen.getByLabelText(`Select QQQ (${"asset_class" in overrides ? overrides.asset_class : "stock"})`));
    expect(screen.getByText(reason)).toBeVisible();
    expect(screen.getByRole("button", { name: "Explore selected data" })).toBeDisabled();
  });

  it("requires an explicit choice when multiple shared series exist", async () => {
    const user = userEvent.setup();
    render(<DatasetInventory datasets={[row("SPY"), row("QQQ"), row("SPY", { timeframe: "1Min" }), row("QQQ", { timeframe: "1Min" })]} complete onExplore={vi.fn()} />);
    await user.click(screen.getByLabelText("Select SPY (stock)"));
    await user.click(screen.getByLabelText("Select QQQ (stock)"));
    expect(screen.getByRole("button", { name: "Explore selected data" })).toBeDisabled();
    await user.selectOptions(screen.getByLabelText("Shared timeframe and source"), JSON.stringify(["stock", "1Hour", "alpaca"]));
    expect(screen.getByRole("button", { name: "Explore selected data" })).toBeEnabled();
  });

  it("labels partial discovery and retains selection across inventory paging and appended API pages", async () => {
    const user = userEvent.setup(); const datasets = Array.from({ length: 13 }, (_, i) => row(`S${String(i).padStart(2, "0")}`));
    const { rerender } = render(<DatasetInventory datasets={datasets} complete={false} onExplore={vi.fn()} />);
    expect(screen.getByText(/Inventory is incomplete/)).toBeVisible();
    await user.click(screen.getByLabelText("Select S00 (stock)"));
    await user.click(screen.getByRole("button", { name: "Next symbols" }));
    await user.click(screen.getByLabelText("Select S12 (stock)"));
    rerender(<DatasetInventory datasets={[...datasets, row("SPY")]} complete onExplore={vi.fn()} />);
    expect(screen.getByRole("button", { name: "Remove S00" })).toBeVisible();
    expect(screen.getByRole("button", { name: "Remove S12" })).toBeVisible();
    await user.type(screen.getByRole("searchbox"), "SPY");
    expect(screen.getByLabelText("Select SPY (stock)")).toBeVisible();
    await user.clear(screen.getByRole("searchbox"));
    await user.type(screen.getByRole("searchbox"), "missing");
    expect(screen.getByText(/No symbols match the loaded inventory/)).toBeVisible();
  });
});
