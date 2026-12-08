import { TriangleAlert } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";

// Shown after "Load example": the form holds made-up data, and sending it would check a track
// that is not the person's own. Yellow like the other "be careful" status colours.
export function ExampleNotice({ onClear, disabled }: { onClear: () => void; disabled: boolean }) {
  return (
    <Alert
      className="border-neon-yellow/60 bg-neon-yellow/15 text-neon-yellow"
      data-testid="example-notice"
    >
      <TriangleAlert aria-hidden />
      <AlertTitle className="font-semibold">This is example data</AlertTitle>
      <AlertDescription className="flex flex-col items-start gap-2 text-foreground">
        <p>It is not your track. Clear the form before you check your own track.</p>
        <Button type="button" variant="outline" size="sm" disabled={disabled} onClick={onClear}>
          Clear form
        </Button>
      </AlertDescription>
    </Alert>
  );
}
