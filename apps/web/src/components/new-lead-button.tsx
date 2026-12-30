import { Link } from "react-router";

import { Button } from "./ui/button";

/** The main action on the list screens. */
export function NewLeadButton() {
  return (
    <Button asChild>
      <Link to="/leads/new">New lead</Link>
    </Button>
  );
}
