import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import CoveragePage from "@/app/coverage/page";
import * as api from "@/lib/api";
import * as sessionHook from "@/lib/useSession";

vi.mock("@/lib/useSession");
vi.mock("next/navigation", () => ({ usePathname: () => "/coverage" }));
vi.mock("@/lib/api", async (importOriginal) => {
  const actual = await importOriginal<typeof api>();
  return {
    ...actual,
    listCoverageSpecs: vi.fn(),
    startCoverageRun: vi.fn(),
    workCoverageRun: vi.fn(),
    getCoverageRun: vi.fn(),
  };
});

const SPEC: api.CoverageSpec = {
  spec_ref: "specs/003-retry/spec.md",
  title: "Retry jobs",
  source_url: "https://github.com/acme/w/blob/HEAD/specs/003-retry/spec.md",
  kind: "repo",
  latest_run: null,
};

function run(overrides: Partial<api.CoverageRun>): api.CoverageRun {
  return {
    run_id: "r1",
    spec_ref: SPEC.spec_ref,
    spec_title: "Retry jobs",
    spec_url: SPEC.source_url,
    status: "running",
    created_at: "2026-12-10T00:00:00Z",
    total: 2,
    judged: 0,
    counts: { done: 0, partial: 0, missing: 0, needs_human: 0 },
    vector_search: true,
    drifted: 0,
    new_in_spec: [],
    requirements: [
      { key: "FR-001", text: "Retry with backoff", line: 3, status: "pending", reason: null, evidence: [], task_claims: [], drift: null },
      { key: "FR-002", text: "Export CSV", line: 4, status: "pending", reason: null, evidence: [], task_claims: [], drift: null },
    ],
    ...overrides,
  };
}

beforeEach(() => {
  vi.mocked(sessionHook.useSession).mockReturnValue({
    session: { access_token: "fake-token" } as never,
    loading: false,
    token: "fake-token",
    signInWithEmail: vi.fn(),
    signOut: vi.fn(),
  });
});

describe("CoveragePage", () => {
  it("runs coverage until complete and shows statuses, evidence origins and task claims", async () => {
    vi.mocked(api.listCoverageSpecs).mockResolvedValue([SPEC]);
    vi.mocked(api.startCoverageRun).mockResolvedValue(run({}));
    vi.mocked(api.workCoverageRun).mockResolvedValue(
      run({
        status: "complete",
        judged: 2,
        counts: { done: 1, partial: 0, missing: 1, needs_human: 0 },
        requirements: [
          {
            key: "FR-001", text: "Retry with backoff", line: 3, status: "done",
            reason: "Retries back off exponentially.",
            evidence: [
              { artifact_id: "a", title: "src/jobs.py", source_url: "https://x/jobs.py", artifact_type: "source_file", origin: "explicit", why: "listed in task T010", cited: true },
              { artifact_id: "b", title: "src/util.py", source_url: "https://x/util.py", artifact_type: "source_file", origin: "inferred", why: "similar wording (search match)", cited: false },
            ],
            task_claims: [{ task_id: "T010", done: true }],
            drift: null,
          },
          { key: "FR-002", text: "Export CSV", line: 4, status: "missing", reason: "No implementing evidence was found in the connected sources.", evidence: [], task_claims: [], drift: null },
        ],
      }),
    );

    render(<CoveragePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Run coverage for Retry jobs" }));

    await waitFor(() => expect(screen.getByText("1 of 2 done")).toBeInTheDocument());
    const fr1 = screen.getByTestId("req-FR-001");
    expect(fr1).toHaveTextContent("Done");
    expect(fr1).toHaveTextContent("Explicit link");
    expect(fr1).toHaveTextContent("Inferred match");
    expect(fr1).toHaveTextContent("T010 ☑");
    expect(screen.getByTestId("req-FR-002")).toHaveTextContent("Missing");
    expect(api.startCoverageRun).toHaveBeenCalledWith("fake-token", SPEC.spec_ref);
  });

  it("opens the last run without starting a new one", async () => {
    vi.mocked(api.listCoverageSpecs).mockResolvedValue([
      { ...SPEC, latest_run: { run_id: "r1", status: "complete", created_at: "2026-12-10T00:00:00Z" } },
    ]);
    vi.mocked(api.getCoverageRun).mockResolvedValue(run({ status: "complete", judged: 2 }));
    vi.mocked(api.startCoverageRun).mockClear();

    render(<CoveragePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open last run" }));

    await waitFor(() => expect(screen.getByTestId("coverage-run")).toBeInTheDocument());
    expect(api.startCoverageRun).not.toHaveBeenCalled();
  });

  it("shows drift on a requirement and a re-run banner", async () => {
    vi.mocked(api.listCoverageSpecs).mockResolvedValue([
      { ...SPEC, latest_run: { run_id: "r1", status: "complete", created_at: "2026-12-10T00:00:00Z" } },
    ]);
    const base = run({ status: "complete", judged: 2 });
    base.requirements[0] = {
      ...base.requirements[0],
      status: "done",
      drift: {
        kind: "code_changed",
        detail: "1 cited item changed after this was verified.",
        changed: [{ artifact_id: "a", title: "src/jobs.py", source_url: "https://x/jobs.py", removed: false }],
      },
    };
    vi.mocked(api.getCoverageRun).mockResolvedValue({
      ...base,
      drifted: 1,
      new_in_spec: [{ key: "FR-003", text: "Email a summary", line: 9 }],
    });

    render(<CoveragePage />);
    fireEvent.click(await screen.findByRole("button", { name: "Open last run" }));

    const fr1 = await screen.findByTestId("req-FR-001");
    expect(fr1).toHaveTextContent("Code changed since verified");
    expect(fr1).toHaveTextContent("src/jobs.py");
    expect(screen.getByTestId("drift-banner")).toHaveTextContent("1 requirement changed since this run. 1 new in the spec (FR-003).");
  });

  it("explains an empty workspace", async () => {
    vi.mocked(api.listCoverageSpecs).mockResolvedValue([]);
    render(<CoveragePage />);
    expect(await screen.findByText(/No specs found/)).toBeInTheDocument();
  });
});
