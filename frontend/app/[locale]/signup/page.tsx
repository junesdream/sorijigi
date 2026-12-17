import { Suspense } from "react";

import { SignupForm } from "@/components/auth/signup-form";
import { PageShell } from "@/components/page-shell";
import { pageMetadata } from "@/lib/page-metadata";

export async function generateMetadata({ params }: PageProps<"/[locale]/signup">) {
  return pageMetadata(params, "signup");
}

export default function SignupPage() {
  return (
    <PageShell>
      <Suspense>
        <SignupForm />
      </Suspense>
    </PageShell>
  );
}
