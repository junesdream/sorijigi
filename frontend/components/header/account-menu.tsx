"use client";

import { UserRoundIcon } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Link, useRouter } from "@/i18n/navigation";
import { logOut } from "@/lib/auth-calls";
import { loadSession } from "@/lib/load-session";
import { useSession } from "@/lib/session";

// The address in the bar, at most about 12 rem: the part before the "@" is shortened, the domain
// stays (that is what tells two accounts apart). Only the icon on a phone; the menu shows it all.
function ShortEmail({ text }: { text: string }) {
  const at = text.lastIndexOf("@");
  const [local, domain] = at > 0 ? [text.slice(0, at), text.slice(at)] : [text, ""];
  return (
    <span data-testid="account-email" title={text} className="hidden max-w-48 min-w-0 sm:flex">
      <span className="min-w-0 truncate">{local}</span>
      {domain && <span className="max-w-28 shrink-0 truncate">{domain}</span>}
    </span>
  );
}

// The account part of the top bar. Signed out: "Log in" and "Sign up". Signed in: the address
// (only the icon on a phone) and a menu with the logout. Nothing while the session is unknown or
// the API cannot be reached (the pages say so), so a signed-in person never sees the buttons flash.
export function AccountMenu() {
  const t = useTranslations("auth.account");
  const session = useSession();
  const router = useRouter();
  const [leaving, setLeaving] = useState(false);

  useEffect(() => {
    void loadSession();
  }, []);

  async function leave() {
    setLeaving(true);
    await logOut();
    setLeaving(false);
    router.replace("/login");
  }

  if (session.status === "signedOut") {
    return (
      <div role="group" aria-label={t("label")} className="flex items-center gap-1.5">
        <Button asChild variant="ghost" size="sm">
          <Link href="/login">{t("login")}</Link>
        </Button>
        <Button asChild size="sm">
          <Link href="/signup">{t("signup")}</Link>
        </Button>
      </div>
    );
  }
  if (session.status !== "signedIn") return null;

  const { user } = session;
  const name = user.is_demo ? t("demo") : user.email;
  return (
    <DropdownMenu modal={false}>
      <DropdownMenuTrigger asChild>
        <Button variant="ghost" size="sm" aria-label={t("menu", { name })} data-testid="account-menu">
          <UserRoundIcon aria-hidden="true" />
          <ShortEmail text={name} />
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-48 max-w-[min(22rem,calc(100vw-2rem))]">
        <DropdownMenuLabel className="font-normal break-all text-muted-foreground">
          {user.is_demo ? t("demo") : t("signedInAs", { email: user.email })}
        </DropdownMenuLabel>
        {!user.is_demo && (
          <>
            <DropdownMenuSeparator />
            <DropdownMenuItem
              disabled={leaving}
              onSelect={(event) => {
                event.preventDefault(); // keep the menu while logging out, then leave the page
                void leave();
              }}
            >
              {leaving ? t("loggingOut") : t("logout")}
            </DropdownMenuItem>
          </>
        )}
      </DropdownMenuContent>
    </DropdownMenu>
  );
}
