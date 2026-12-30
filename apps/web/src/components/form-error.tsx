/** The server's message when a form is refused. role="alert" makes screen readers read it out. */
export function FormError({ message }: { message: string | null | undefined }) {
  if (!message) return null;
  return (
    <p
      role="alert"
      className="rounded-md border border-destructive/30 bg-destructive-container px-3 py-2 text-[13px] text-destructive"
    >
      {message}
    </p>
  );
}
