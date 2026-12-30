/**
 * A case's notes, newest first, and a box to add one. Notes are fixed once
 * written (CLAUDE.md, Notes): no editing or deleting; a wrong note is
 * corrected by adding another. They can be added to not-proceeding cases too.
 */
import { useQueryClient } from "@tanstack/react-query";
import { useState, type SubmitEvent } from "react";

import { $api } from "@/api/client";
import { errorMessage } from "@/api/errors";
import type { components } from "@/api/schema";
import { FormError } from "@/components/form-error";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { formatUkDateTime } from "@/lib/format";

type Note = components["schemas"]["NoteResponse"];

/** The API's limit (case_notes.body). */
export const NOTE_MAX_LENGTH = 5000;

export function Notes({ caseId, notes }: { caseId: string; notes: Note[] }) {
  const queryClient = useQueryClient();
  const [text, setText] = useState("");
  const add = $api.useMutation("post", "/api/cases/{case_id}/notes");
  const left = NOTE_MAX_LENGTH - text.length;

  function submit(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (text.trim() === "") return;
    add.mutate(
      { params: { path: { case_id: caseId } }, body: { body: text } },
      {
        onSuccess: () => {
          setText("");
          void queryClient.invalidateQueries();
        },
      },
    );
  }

  return (
    <section aria-labelledby="notes" className="flex flex-col gap-3">
      <h2 id="notes" className="text-sm font-semibold">
        Notes <span className="font-normal text-muted-foreground">· {notes.length}</span>
      </h2>
      <form onSubmit={submit} aria-label="Add a note" className="flex flex-col gap-2">
        <FormError message={errorMessage(add.error)} />
        <label htmlFor="new-note" className="sr-only">
          New note
        </label>
        <Textarea
          id="new-note"
          placeholder="Add a note, e.g. Called client, waiting on payslips"
          maxLength={NOTE_MAX_LENGTH}
          value={text}
          onChange={(e) => {
            setText(e.target.value);
          }}
        />
        <div className="flex items-center gap-3">
          <Button type="submit" size="sm" disabled={add.isPending || text.trim() === ""}>
            Add note
          </Button>
          {left < 500 && (
            <span className="text-xs text-muted-foreground tabular-nums">
              {left} characters left
            </span>
          )}
        </div>
      </form>
      {notes.length > 0 && (
        <ol aria-label="Notes, newest first" className="flex flex-col rounded-lg border bg-card">
          {notes.map((note) => (
            <li key={note.id} className="border-t border-line px-4 py-3 first:border-t-0">
              <time
                dateTime={note.created_at}
                className="text-xs text-muted-foreground tabular-nums"
              >
                {formatUkDateTime(note.created_at)}
              </time>
              {/* Line breaks as typed; text only, never HTML. */}
              <p className="mt-1 whitespace-pre-wrap">{note.body}</p>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}
