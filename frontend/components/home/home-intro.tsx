// The one sentence under the header: what the app is for, in the words of a musician. It wraps at
// about 800 px, so on a big screen it stays two lines instead of one long one.
export function HomeIntro() {
  return (
    <p className="text-backdrop mx-auto w-fit max-w-[800px] px-4 py-2 text-center text-muted-foreground">
      Check whether you may release and earn money with a track made with AI tools, based on the
      official rules of the tool and the platforms.
    </p>
  );
}
