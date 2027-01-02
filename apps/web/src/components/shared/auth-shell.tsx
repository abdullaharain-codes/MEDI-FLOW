import type { ReactNode } from "react";

import { Card } from "@/components/ui/card";
import { messages } from "@/lib/messages";

export function AuthShell({ children }: { children: ReactNode }) {
  return (
    <main className="flex min-h-dvh w-full items-center justify-center bg-background px-4 py-8 sm:px-6">
      <div className="w-full max-w-md">
        <p className="mb-4 text-center text-section font-semibold text-primary">
          {messages.common.appName}
        </p>
        <Card>{children}</Card>
      </div>
    </main>
  );
}
