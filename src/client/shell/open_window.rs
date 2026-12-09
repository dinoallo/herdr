use super::*;

#[derive(Debug, Clone, PartialEq, Eq)]
enum OpenWindowTarget {
    Local {
        session: String,
    },
    Remote {
        target: String,
        session: String,
        /// Pre-quoted shell word for the remote Herdr executable. The remote
        /// shell parses it, so `"$HOME/..."` must survive the local shell.
        herdr: String,
    },
}

impl ClientShellState {
    pub(crate) fn open_window_command(&self) -> &str {
        &self.config.open_window_command
    }

    pub(crate) fn set_open_window_error(&mut self, message: impl Into<String>) {
        self.set_endpoint_error(message);
    }

    pub(super) fn open_agent_in_new_window(
        &mut self,
        pane_id: String,
        outcome: &mut ClientShellInput,
    ) {
        if self.config.open_window_command.trim().is_empty() {
            self.set_endpoint_error("Set ui.open_window_command to open an agent in a new window.");
            outcome.repaint = true;
            return;
        }
        let target = self.open_window_target();
        let command = open_window_command(&target, &pane_id, &local_herdr_command());
        outcome
            .actions
            .push(ClientShellAction::OpenWindow { command });
    }

    fn open_window_target(&self) -> OpenWindowTarget {
        if let Some(target) = non_empty_env(crate::remote::REMOTE_TARGET_ENV_VAR) {
            let session = non_empty_env(crate::remote::REMOTE_SESSION_ENV_VAR)
                .unwrap_or_else(default_session);
            let herdr = non_empty_env(crate::remote::REMOTE_BIN_ENV_VAR)
                .unwrap_or_else(|| "herdr".to_string());
            return OpenWindowTarget::Remote {
                target,
                session,
                herdr,
            };
        }
        if let Some(endpoint) = self
            .endpoints
            .iter()
            .find(|endpoint| endpoint.endpoint_id == self.active_endpoint_id)
        {
            if let (Some(target), Some(session)) =
                (endpoint.target.clone(), endpoint.session.clone())
            {
                let herdr = match &endpoint.endpoint_id {
                    ClientEndpointId::Ssh(profile_id) => {
                        crate::client::endpoint::SshMetadataCache::new(
                            &profile_id.to_string(),
                            &target,
                            &session,
                        )
                        .ok()
                        .and_then(|cache| cache.load())
                        .map(|metadata| shell_quote(&metadata.executable))
                        .unwrap_or_else(|| "herdr".to_string())
                    }
                    ClientEndpointId::Local => "herdr".to_string(),
                };
                return OpenWindowTarget::Remote {
                    target,
                    session,
                    herdr,
                };
            }
        }
        OpenWindowTarget::Local {
            session: crate::session::active_name().unwrap_or_else(default_session),
        }
    }
}

fn non_empty_env(name: &str) -> Option<String> {
    std::env::var(name)
        .ok()
        .filter(|value| !value.trim().is_empty())
}

fn default_session() -> String {
    crate::session::DEFAULT_SESSION_NAME.to_string()
}

fn local_herdr_command() -> String {
    std::env::current_exe()
        .map(|path| path.display().to_string())
        .unwrap_or_else(|_| "herdr".to_string())
}

fn open_window_command(target: &OpenWindowTarget, pane_id: &str, local_herdr: &str) -> String {
    match target {
        OpenWindowTarget::Local { session } => format!(
            "{}{} agent attach {}",
            shell_quote(local_herdr),
            session_args(session),
            shell_quote(pane_id)
        ),
        OpenWindowTarget::Remote {
            target,
            session,
            herdr,
        } => {
            let remote = format!(
                "{}{} agent attach {}",
                herdr,
                session_args(session),
                shell_quote(pane_id)
            );
            format!("ssh -t {} {}", shell_quote(target), shell_quote(&remote))
        }
    }
}

fn session_args(session: &str) -> String {
    if session == crate::session::DEFAULT_SESSION_NAME {
        String::new()
    } else {
        format!(" --session {}", shell_quote(session))
    }
}

fn shell_quote(value: &str) -> String {
    if !value.is_empty()
        && value.chars().all(|ch| {
            ch.is_ascii_alphanumeric()
                || matches!(
                    ch,
                    '@' | '%' | '_' | '+' | '=' | ':' | ',' | '.' | '/' | '-'
                )
        })
    {
        value.to_string()
    } else {
        format!("'{}'", value.replace('\'', "'\\''"))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn local_command_uses_the_current_herdr_and_quotes_arguments() {
        let target = OpenWindowTarget::Local {
            session: "work".into(),
        };
        assert_eq!(
            open_window_command(&target, "w1:p1", "/opt/her dr/herdr"),
            "'/opt/her dr/herdr' --session work agent attach w1:p1"
        );
    }

    #[test]
    fn local_command_omits_the_default_session_flag() {
        let target = OpenWindowTarget::Local {
            session: "default".into(),
        };
        assert_eq!(
            open_window_command(&target, "w1:p1", "/opt/herdr"),
            "/opt/herdr agent attach w1:p1"
        );
    }

    #[test]
    fn remote_command_wraps_the_remote_attach_in_ssh() {
        let target = OpenWindowTarget::Remote {
            target: "yun-dev".into(),
            session: "work".into(),
            herdr: "/home/dev/.local/bin/herdr".into(),
        };
        assert_eq!(
            open_window_command(&target, "w1:p1", "herdr"),
            "ssh -t yun-dev '/home/dev/.local/bin/herdr --session work agent attach w1:p1'"
        );
    }

    #[test]
    fn remote_command_keeps_a_prequoted_home_relative_executable() {
        let target = OpenWindowTarget::Remote {
            target: "yun-dev".into(),
            session: "work".into(),
            herdr: "\"$HOME/.local/bin/herdr\"".into(),
        };
        assert_eq!(
            open_window_command(&target, "w1:p1", "herdr"),
            "ssh -t yun-dev '\"$HOME/.local/bin/herdr\" --session work agent attach w1:p1'"
        );
    }

    #[test]
    fn shell_quote_escapes_single_quotes() {
        assert_eq!(shell_quote("plain"), "plain");
        assert_eq!(shell_quote("with space"), "'with space'");
        assert_eq!(shell_quote("it's"), "'it'\\''s'");
    }
}
