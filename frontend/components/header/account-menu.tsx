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
          <span data-testid="account-email" className="hidden max-w-[14rem] truncate sm:inline">
            {name}
          </span>
        </Button>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-auto min-w-48 max-w-[min(22rem,calc(100vw-2rem))]">
        <DropdownMenuLabel className="truncate font-normal text-muted-foreground">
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
