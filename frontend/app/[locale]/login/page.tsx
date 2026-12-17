import { Suspense } from "react";

import { LoginForm } from "@/components/auth/login-form";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/login">) {
  return pageMetadata(params, "login");
}

// Outside the gate on purpose: this is where the gate sends people. The Suspense is for
// useSearchParams (`?next=`), which is only known in the browser.
export default function LoginPage() {
  return (
    <PageShell>
      <Suspense>
        <LoginForm />
      </Suspense>
    </PageShell>
  );
}
