import { AppShell } from "@/features/shell/AppShell";

export interface HomePageProps {
  onSignOut?: () => void;
  isSigningOut?: boolean;
}

export function HomePage({ onSignOut, isSigningOut = false }: HomePageProps) {
  return <AppShell onSignOut={onSignOut} isSigningOut={isSigningOut} />;
}
