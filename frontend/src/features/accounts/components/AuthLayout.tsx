import { MessageSquare } from "lucide-react";
import * as React from "react";
import {
  Card,
  CardContent,
  CardDescription,
  CardFooter,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface AuthLayoutProps {
  title: string;
  description?: string;
  footer?: React.ReactNode;
  children: React.ReactNode;
  className?: string;
}

export function AuthLayout({
  title,
  description,
  footer,
  children,
  className,
}: AuthLayoutProps) {
  return (
    <div className="flex min-h-dvh w-full flex-col items-center justify-center bg-background px-4 py-10 sm:px-6">
      <div className="mb-6 flex items-center gap-2.5">
        <span
          aria-hidden="true"
          className="inline-flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-primary-foreground"
        >
          <MessageSquare aria-hidden="true" className="h-4 w-4" />
        </span>
        <span className="text-base font-semibold tracking-tight text-foreground">
          RealTimeChat
        </span>
      </div>

      <main className={cn("w-full max-w-md", className)}>
        <Card>
          <CardHeader>
            <CardTitle as="h1">{title}</CardTitle>
            {description ? <CardDescription>{description}</CardDescription> : null}
          </CardHeader>
          <CardContent>{children}</CardContent>
          {footer ? (
            <CardFooter className="flex flex-col items-center gap-2 border-t border-border pt-5 text-center text-sm text-muted-foreground">
              {footer}
            </CardFooter>
          ) : null}
        </Card>
      </main>
    </div>
  );
}
