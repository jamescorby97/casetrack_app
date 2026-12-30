/**
 * The 10 recovery codes, shown once. The adviser must tick that they've
 * saved them before moving on (decided: losing them means a manual reset).
 */
import { useState } from "react";

import { Button } from "@/components/ui/button";

export function RecoveryCodes({ codes, onDone }: { codes: string[]; onDone: () => void }) {
  const [saved, setSaved] = useState(false);
  const [copied, setCopied] = useState(false);
  const text = codes.join("\n");

  function copy() {
    void navigator.clipboard.writeText(text).then(() => {
      setCopied(true);
    });
  }

  function download() {
    const file = new Blob([`Casetrack recovery codes\nEach code works once.\n\n${text}\n`], {
      type: "text/plain",
    });
    const link = document.createElement("a");
    link.href = URL.createObjectURL(file);
    link.download = "casetrack-recovery-codes.txt";
    link.click();
    URL.revokeObjectURL(link.href);
  }

  return (
    <div className="flex flex-col gap-4">
      <p>
        If you lose your phone, each of these codes lets you log in once. Keep them somewhere safe,
        like a password manager.{" "}
        <strong className="font-semibold">They won&apos;t be shown again.</strong>
      </p>
      <ol
        aria-label="Recovery codes"
        className="grid grid-cols-2 gap-x-6 gap-y-1.5 rounded-md border bg-sidebar px-4 py-3 font-mono text-[13px]"
      >
        {codes.map((code) => (
          <li key={code}>{code}</li>
        ))}
      </ol>
      <div className="flex gap-2">
        <Button variant="outline" size="sm" onClick={copy}>
          {copied ? "Copied" : "Copy codes"}
        </Button>
        <Button variant="outline" size="sm" onClick={download}>
          Download as .txt
        </Button>
      </div>
      <label className="flex items-start gap-2 text-[13px]">
        <input
          type="checkbox"
          checked={saved}
          onChange={(e) => {
            setSaved(e.target.checked);
          }}
          className="mt-0.5 size-4 accent-primary"
        />
        I&apos;ve saved these codes somewhere safe
      </label>
      <Button disabled={!saved} onClick={onDone}>
        Continue to Casetrack
      </Button>
    </div>
  );
}
