"""Borrado real en el VFS: arboles, protecciones y nombres literales."""

import pytest


def test_recursive_delete_persists_and_can_recreate(shell):
    shell.ok('mkdir "Mis Fotos"', 'mkdir "Mis Fotos/sub"', 'touch "Mis Fotos/sub/a.txt"')
    shell.ok('rm -r "Mis Fotos"')
    assert shell.node('/home/estudiante/Mis Fotos') is None
    shell.ok('mkdir "Mis Fotos"', 'rmdir "Mis Fotos"')


def test_rmdir_rejects_nonempty_and_files(shell):
    shell.ok('mkdir nueva', 'touch nueva/a.txt')
    assert shell.run('rmdir nueva').exit_code == 1
    assert shell.node('/home/estudiante/nueva/a.txt') is not None
    assert shell.run('rmdir nueva/a.txt').exit_code == 1
    assert shell.run('rm nueva').exit_code == 1
    shell.ok('rm nueva/a.txt', 'rmdir nueva')


@pytest.mark.parametrize('path', ['/', '/home', '/home/estudiante', '.', '..'])
@pytest.mark.parametrize('command', ['rm -r', 'rmdir'])
def test_protected_roots_are_unchanged(shell, command, path):
    before = shell.out('ls')
    assert shell.run(f'{command} {path}').exit_code == 1
    assert shell.out('ls') == before


def test_cannot_remove_current_directory_or_ancestor(shell):
    shell.ok('mkdir padre', 'mkdir padre/hija', 'cd padre/hija')
    for command in ['rm -r .', 'rm -r ..', 'rmdir .']:
        assert shell.run(command).exit_code == 1
        assert shell.cwd() == '/home/estudiante/padre/hija'
    shell.ok('cd ../..', 'rm -R padre')


def test_option_terminator_and_partial_failure(shell):
    shell.ok('mkdir -- -r', 'mkdir otra')
    shell.ok('rmdir -- -r')
    shell.ok('mkdir -- -r', 'touch ./-r/a', 'rm -r -- -r')
    assert shell.node('/home/estudiante/-r') is None
    result = shell.run('rm -r inexistente otra')
    assert result.exit_code == 1 and result.filesystem_changed
    assert shell.node('/home/estudiante/otra') is None


def test_deletion_is_isolated_between_sessions(make_shell):
    first, second = make_shell(), make_shell()
    first.ok('mkdir privada', 'touch privada/a')
    second.ok('mkdir privada', 'touch privada/a')
    first.ok('rm -r privada')
    assert second.node('/home/estudiante/privada/a') is not None
