// One hook per API call. Pages that show work in progress poll until it's done: the worker
// runs in the background, and polling every 2 seconds is simple and enough at this scale.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./client";
import { isBusy } from "../mock";
import { dayStart } from "../today";
import type {
  AskOut,
  FullReport,
  Given,
  ImportIn,
  SetDetail,
  SetIn,
  SpaceDetail,
  SpaceKind,
  SubmissionIn,
} from "./client";

const POLL_MS = 2000;

const keys = {
  spaces: (kind: SpaceKind) => ["spaces", { kind }] as const,
  space: (id: string) => ["spaces", id] as const,
  allSpaces: ["spaces"] as const,
  pages: (id: string) => ["documents", id, "pages"] as const,
  set: (id: string) => ["sets", id] as const,
  response: (id: string) => ["responses", id] as const,
  mock: (id: string) => ["mock-interviews", id] as const,
  coding: (id: string) => ["coding", id] as const,
  submission: (id: string) => ["submissions", id] as const,
  asks: (questionId: string) => ["asks", questionId] as const,
  fullInterviews: ["full-interviews"] as const,
  fullInterview: (id: string) => ["full-interviews", id] as const,
  today: ["today"] as const,
};

export function isWorking(space: SpaceDetail): boolean {
  return (
    space.imports.some((i) => i.status === "queued" || i.status === "fetching") ||
    space.documents.some((d) => d.status === "queued" || d.status === "parsing") ||
    space.sets.some((s) => s.status === "queued" || s.status === "generating")
  );
}

export function isPending(set: SetDetail): boolean {
  return set.status === "queued" || set.status === "generating";
}

export function useSpaces(kind: SpaceKind) {
  return useQuery({
    queryKey: keys.spaces(kind),
    queryFn: async () => unwrap(await api.GET("/api/spaces", { params: { query: { kind } } })),
  });
}

export function useSpace(id: string) {
  return useQuery({
    queryKey: keys.space(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/spaces/{space_id}", { params: { path: { space_id: id } } })),
    refetchInterval: (query) => (query.state.data && isWorking(query.state.data) ? POLL_MS : false),
  });
}

export function useCreateSpace(kind: SpaceKind) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (name: string) =>
      unwrap(await api.POST("/api/spaces", { body: { name, kind } })),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.spaces(kind) }),
  });
}

export function useDeleteSpace() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(await api.DELETE("/api/spaces/{space_id}", { params: { path: { space_id: id } } })),
    onSuccess: (_, id) => {
      client.removeQueries({ queryKey: keys.space(id) });
      return client.invalidateQueries({ queryKey: keys.allSpaces });
    },
  });
}

export function useUploadDocument(spaceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (file: File) =>
      unwrap(
        await api.POST("/api/spaces/{space_id}/documents", {
          params: { path: { space_id: spaceId } },
          // The schema describes the upload as a string field; it is sent as a form file.
          body: { file: "" },
          bodySerializer: () => {
            const form = new FormData();
            form.append("file", file);
            return form;
          },
        }),
      ),
    onSettled: () => client.invalidateQueries({ queryKey: keys.space(spaceId) }),
  });
}

export function useCreateImport() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ spaceId, ...body }: ImportIn & { spaceId: string }) =>
      unwrap(
        await api.POST("/api/spaces/{space_id}/imports", {
          params: { path: { space_id: spaceId } },
          body,
        }),
      ),
    onSuccess: (_, { spaceId }) => client.invalidateQueries({ queryKey: keys.space(spaceId) }),
  });
}

export function useDocumentPages(documentId: string | null) {
  return useQuery({
    queryKey: keys.pages(documentId ?? ""),
    enabled: documentId !== null,
    staleTime: Infinity, // a parsed document never changes
    queryFn: async () =>
      unwrap(
        await api.GET("/api/documents/{document_id}/pages", {
          params: { path: { document_id: documentId ?? "" } },
        }),
      ),
  });
}

export function useCreateSet(spaceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: SetIn) =>
      unwrap(
        await api.POST("/api/spaces/{space_id}/sets", {
          params: { path: { space_id: spaceId } },
          body,
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.space(spaceId) }),
  });
}

/** A set mixed from the questions a space already has: ready at once, and free. */
export function useCreateMix(spaceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (count: number) =>
      unwrap(
        await api.POST("/api/spaces/{space_id}/mixes", {
          params: { path: { space_id: spaceId } },
          body: { count },
        }),
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: keys.space(spaceId) }),
  });
}

export function usePracticeSet(id: string) {
  return useQuery({
    queryKey: keys.set(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/sets/{set_id}", { params: { path: { set_id: id } } })),
    refetchInterval: (query) => (query.state.data && isPending(query.state.data) ? POLL_MS : false),
  });
}

/** Refetches a set: after an interview round, so a retake shows each question's last rating. */
export function useRefreshSet(id: string) {
  const client = useQueryClient();
  return () => client.invalidateQueries({ queryKey: keys.set(id) });
}

export function useSubmitAttempt(set: SetDetail) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (answers: Record<string, Given>) =>
      unwrap(
        await api.POST("/api/sets/{set_id}/attempts", {
          params: { path: { set_id: set.id } },
          body: {
            answers: Object.entries(answers).map(([question_id, answer]) => ({
              question_id,
              answer,
            })),
          },
        }),
      ),
    // The space's page shows each set's latest score.
    onSuccess: () => client.invalidateQueries({ queryKey: keys.space(set.space_id) }),
  });
}

/** Sends a typed answer to an interview question; the worker then writes feedback on it. */
export function useAnswerQuestion() {
  return useMutation({
    mutationFn: async (answer: { questionId: string; text: string; followUps: number }) =>
      unwrap(
        await api.POST("/api/questions/{question_id}/responses", {
          params: { path: { question_id: answer.questionId } },
          body: { text: answer.text, follow_ups: answer.followUps },
        }),
      ),
  });
}

/** What the candidate can do next with an answer: reply to the follow-up, skip it for the
 * feedback, or ask again for whatever failed. Each puts the response back in the queue. */
export type NextMove =
  { action: "reply"; text: string } | { action: "finish" } | { action: "retry" };

export function useContinueResponse(id: string) {
  const client = useQueryClient();
  const params = { path: { response_id: id } };
  return useMutation({
    mutationFn: async (move: NextMove) =>
      unwrap(
        move.action === "reply"
          ? await api.POST("/api/responses/{response_id}/replies", {
              params,
              body: { text: move.text },
            })
          : move.action === "finish"
            ? await api.POST("/api/responses/{response_id}/finish", { params })
            : await api.POST("/api/responses/{response_id}/retry", { params }),
      ),
    // Polling stopped while Alfred waited for the candidate; the new status restarts it.
    onSuccess: (response) => client.setQueryData(keys.response(id), response),
  });
}

/** An answer, its follow-ups and its feedback, polled while Alfred is reading. */
export function useResponse(id: string | null) {
  return useQuery({
    queryKey: keys.response(id ?? ""),
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/responses/{response_id}", {
          params: { path: { response_id: id ?? "" } },
        }),
      ),
    refetchInterval: (query) => {
      const status = query.state.data?.status;
      return status === "queued" || status === "reading" ? POLL_MS : false;
    },
  });
}

export function useFlagQuestion(setId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ questionId, flagged }: { questionId: string; flagged: boolean }) =>
      unwrap(
        await api.PUT("/api/questions/{question_id}/flag", {
          params: { path: { question_id: questionId } },
          body: { flagged },
        }),
      ),
    onSuccess: (_, { questionId, flagged }) =>
      client.setQueryData<SetDetail>(
        keys.set(setId),
        (set) =>
          set && {
            ...set,
            items: set.items.map((q) => (q.id === questionId ? { ...q, flagged } : q)),
          },
      ),
  });
}

// --- Mock interviews -------------------------------------------------------------------------

export function useMockInterview(id: string) {
  return useQuery({
    queryKey: keys.mock(id),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/mock-interviews/{interview_id}", {
          params: { path: { interview_id: id } },
        }),
      ),
    refetchInterval: (query) => (query.state.data && isBusy(query.state.data) ? POLL_MS : false),
  });
}

export function useStartMock(spaceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (problemId: string) =>
      unwrap(
        await api.POST("/api/spaces/{space_id}/mock-interviews", {
          params: { path: { space_id: spaceId } },
          body: { problem_id: problemId },
        }),
      ),
    onSuccess: (interview) => {
      client.setQueryData(keys.mock(interview.id), interview);
      return client.invalidateQueries({ queryKey: keys.space(spaceId) });
    },
  });
}

type MockAction = { kind: "say"; text: string; moveOn: boolean } | { kind: "retry" | "finish" };

/** Everything the candidate can do in an interview. Each answers with the updated interview,
 * which then polls until the interviewer is done. */
export function useMockAction(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (action: MockAction) => {
      const path = { params: { path: { interview_id: id } } };
      switch (action.kind) {
        case "say":
          return unwrap(
            await api.POST("/api/mock-interviews/{interview_id}/turns", {
              ...path,
              body: { text: action.text, move_on: action.moveOn },
            }),
          );
        case "retry":
          return unwrap(await api.POST("/api/mock-interviews/{interview_id}/retry", path));
        case "finish":
          return unwrap(await api.POST("/api/mock-interviews/{interview_id}/finish", path));
      }
    },
    onSuccess: (interview) => {
      client.setQueryData(keys.mock(id), interview);
      return client.invalidateQueries({ queryKey: keys.space(interview.space_id) });
    },
  });
}

// --- Coding problems ------------------------------------------------------------------------

export function useCodingProblem(id: string) {
  return useQuery({
    queryKey: keys.coding(id),
    queryFn: async () =>
      unwrap(await api.GET("/api/coding/{problem_id}", { params: { path: { problem_id: id } } })),
  });
}

/** Records a run of every case; the browser ran it, the server keeps the result. */
export function useSubmitCode(id: string, spaceId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (body: SubmissionIn) =>
      unwrap(
        await api.POST("/api/coding/{problem_id}/submissions", {
          params: { path: { problem_id: id } },
          body,
        }),
      ),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: keys.coding(id) }),
        client.invalidateQueries({ queryKey: keys.space(spaceId) }),
      ]),
  });
}

// --- Today ----------------------------------------------------------------------------------

/** The interview-prep plan, and each track's progress. Fetched again on every visit, so it
 * follows whatever was just practised. */
export function useToday() {
  return useQuery({
    queryKey: keys.today,
    queryFn: async () =>
      unwrap(await api.GET("/api/today", { params: { query: { since: dayStart() } } })),
  });
}

// --- Alfred's review of submitted code -----------------------------------------------------

function isWaiting(status: string | null | undefined): boolean {
  return status === "queued" || status === "working";
}

/** A submission with its review, polled while Alfred is reading the code. */
export function useSubmission(id: string | null) {
  return useQuery({
    queryKey: keys.submission(id ?? ""),
    enabled: id !== null,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/coding/submissions/{submission_id}", {
          params: { path: { submission_id: id ?? "" } },
        }),
      ),
    refetchInterval: (query) => (isWaiting(query.state.data?.review_status) ? POLL_MS : false),
  });
}

/** Asks for the review. It is one model call, so it happens only when asked for. */
export function useReviewSubmission(problemId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(
        await api.POST("/api/coding/submissions/{submission_id}/review", {
          params: { path: { submission_id: id } },
        }),
      ),
    onSuccess: (submission) => {
      client.setQueryData(keys.submission(submission.id), submission);
      return client.invalidateQueries({ queryKey: keys.coding(problemId) });
    },
  });
}

// --- Ask Alfred -----------------------------------------------------------------------------

/** What was asked about a question, with the answers; polled while one is being written. */
export function useAsks(questionId: string, enabled: boolean) {
  return useQuery({
    queryKey: keys.asks(questionId),
    enabled,
    queryFn: async () =>
      unwrap(
        await api.GET("/api/questions/{question_id}/asks", {
          params: { path: { question_id: questionId } },
        }),
      ),
    refetchInterval: (query) =>
      query.state.data?.some((ask) => isWaiting(ask.status)) ? POLL_MS : false,
  });
}

export function useAskAlfred(questionId: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async (text: string) =>
      unwrap(
        await api.POST("/api/questions/{question_id}/asks", {
          params: { path: { question_id: questionId } },
          body: { text },
        }),
      ),
    onSuccess: (ask) =>
      client.setQueryData<AskOut[]>(keys.asks(questionId), (asks) => [...(asks ?? []), ask]),
  });
}

// --- Full interviews -------------------------------------------------------------------------

/** The latest full interviews, newest first. Polled while a report waits on a scorecard or
 * on feedback. */
export function useFullInterviews() {
  return useQuery({
    queryKey: keys.fullInterviews,
    queryFn: async () => unwrap(await api.GET("/api/full-interviews")),
    refetchInterval: (query) => (query.state.data?.some((r) => r.pending) ? POLL_MS : false),
  });
}

export function useFullInterview(id: string) {
  return useQuery({
    queryKey: keys.fullInterview(id),
    queryFn: async () =>
      unwrap(
        await api.GET("/api/full-interviews/{interview_id}", {
          params: { path: { interview_id: id } },
        }),
      ),
    refetchInterval: (query) => (query.state.data?.pending ? POLL_MS : false),
  });
}

function useKeepReport() {
  const client = useQueryClient();
  return (report: FullReport) => {
    client.setQueryData(keys.fullInterview(report.id), report);
    return client.invalidateQueries({ queryKey: keys.fullInterviews, exact: true });
  };
}

export function useStartFullInterview() {
  const keep = useKeepReport();
  return useMutation({
    mutationFn: async () => unwrap(await api.POST("/api/full-interviews")),
    onSuccess: keep,
  });
}

/** Ends the part under way: the next one starts, or the interview is over. */
export function useNextPart() {
  const keep = useKeepReport();
  return useMutation({
    mutationFn: async (id: string) =>
      unwrap(
        await api.POST("/api/full-interviews/{interview_id}/next", {
          params: { path: { interview_id: id } },
        }),
      ),
    onSuccess: keep,
  });
}
