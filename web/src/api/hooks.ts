// One hook per API call. Pages that show work in progress poll until it's done: the worker
// runs in the background, and polling every 2 seconds is simple and enough at this scale.
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, unwrap } from "./client";
import type { Given, ImportIn, SetDetail, SetIn, SpaceDetail, SpaceKind } from "./client";

const POLL_MS = 2000;

const keys = {
  spaces: (kind: SpaceKind) => ["spaces", { kind }] as const,
  space: (id: string) => ["spaces", id] as const,
  allSpaces: ["spaces"] as const,
  pages: (id: string) => ["documents", id, "pages"] as const,
  set: (id: string) => ["sets", id] as const,
  response: (id: string) => ["responses", id] as const,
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
    mutationFn: async ({ questionId, text }: { questionId: string; text: string }) =>
      unwrap(
        await api.POST("/api/questions/{question_id}/responses", {
          params: { path: { question_id: questionId } },
          body: { text },
        }),
      ),
  });
}

/** An answer and its feedback, polled until the feedback is written. */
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
