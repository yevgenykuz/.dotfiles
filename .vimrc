" ~/.dotfiles/.vimrc -> symlinked to ~/.vimrc by install.sh (create_links). Tracked.
" What it is for: vim config in folded sections ({{{ }}}): plugins (vim-plug, auto-installed), editing
" behavior (2-space indent, trailing whitespace stripped on save), language support, and the vimwiki TODO
" workflow in ~/projects/todos/. Leader is Space. undodir ~/.vim/undodir is created by install.sh.

" Plugins using Plug ---------------------------------------------------------------------------{{{
" Install vim-plug plugin manager
if empty(glob('~/.vim/autoload/plug.vim'))
  silent !curl -fLo ~/.vim/autoload/plug.vim --create-dirs
    \ https://raw.githubusercontent.com/junegunn/vim-plug/master/plug.vim
  autocmd VimEnter * PlugInstall --sync | source $MYVIMRC
endif

" Install plugins
call plug#begin('~/.vim/plugged')
" Theme
Plug 'morhetz/gruvbox'
" Status bar
Plug 'vim-airline/vim-airline'
Plug 'vim-airline/vim-airline-themes'
" Navigation tree:
Plug 'preservim/nerdtree'
Plug 'preservim/nerdcommenter'
" git integration
Plug 'Xuyuanp/nerdtree-git-plugin'
Plug 'tpope/vim-fugitive'
Plug 'airblade/vim-gitgutter'
" ripgrep integration
Plug 'jremmen/vim-ripgrep'
" fzf integration
Plug 'junegunn/fzf', { 'do': { -> fzf#install() } }
" tmux integration
Plug 'tmux-plugins/vim-tmux'
Plug 'tmux-plugins/vim-tmux-focus-events'
" Whitespaces - better highlighting and auto removal
Plug 'ntpeters/vim-better-whitespace'
" Markdown - syntax
Plug 'godlygeek/tabular'
Plug 'plasticboy/vim-markdown'
" Markdown - live preview with local nodejs server
" Apple silicon fix - after installing the plugin, run `cd ~/.vim/plugged/markdown-preview.nvim`
" and then `yarn install && yarn upgrade`
Plug 'iamcco/markdown-preview.nvim', { 'do': 'cd app && yarn install' }
" Wiki and TODOs management
Plug 'vimwiki/vimwiki'
" Go programming
Plug 'fatih/vim-go', { 'do': ':GoUpdateBinaries' }
" Use tab for auto-completion
Plug 'ervandew/supertab'
" Auto formatter (uses external tools per file type)
Plug 'Chiel92/vim-autoformat'
" Icons (load last)
Plug 'ryanoasis/vim-devicons'
call plug#end()
"}}}

" Key mappings ---------------------------------------------------------------------------------{{{
" Change leader key to space
nnoremap <Space> <NOP>
let mapleader = " "
" Open a new empty buffer
nmap <leader>t :enew<cr>
" Move to the next buffer
nmap <leader><Right> :bnext<CR>
" Move to the previous buffer
nmap <leader><Left> :bprevious<CR>
" Close the current buffer and move to the previous one
nmap <leader><Down> :bp <BAR> bd #<CR>
" Show all open buffers and their status
nmap <leader><Up> :ls<CR>
" Toggle navigation tree
noremap <F1> :NERDTreeToggle<CR>
" Toggle highlighting on/off for current search matches
noremap <F2> :set hlsearch! hlsearch?<CR>
" Toggle between relative line numbers and regular line numbers
nmap <F3> :set invrelativenumber<CR>
" Toggle paste mode to prevent auto indentation and comments
set pastetoggle=<F4>
" Toggle spell check
map <F5> :setlocal spell!<CR>
" Toggle visual line wrapping
map <F6> :set wrap!<CR>
" Toggle visually showing all white space characters
noremap <F7> :set list!<CR>
" Format the entire file
noremap <F8> :Autoformat<CR>
" Insert date string
nnoremap <leader>id :<C-u>put =strftime('%F')<CR>
" TODOs - vimwiki mappings
nmap <Leader>wa :call VimwikiFindAllIncompleteTasks()<CR>
nmap <Leader>wx :call VimwikiFindIncompleteTasks()<CR>
nmap <Leader>ws :call VimwikiSortCompletedTasks()<CR>
nmap <Leader>wb :call VimwikiMoveCompletedTasksToNewFile()<CR>
"}}}

" Color ----------------------------------------------------------------------------------------{{{
" Enable syntax processing
syntax on
" Set color scheme
silent! colorscheme gruvbox
" Set color scheme background
set background=dark
" Set color scheme for status bar
let g:airline_theme='gruvbox'
"}}}

" Tabs -----------------------------------------------------------------------------------------{{{
" Set tab to be 2 characters (2 spaces)
set tabstop=2 softtabstop=2
" Use spaces for tabs
set expandtab
" Shift tab length is 2 spaces
set shiftwidth=2
" Try to match indentation based on code
set smartindent
"}}}

" Layout ---------------------------------------------------------------------------------------{{{
" Show line numbers
set number
" Don't wrap lines when too long (without new line character)
set nowrap
" Add new line characters when lines are too long
set tw=100
" Draw a wrapping column for 100 characters
set colorcolumn=100
" Make navigation tree show hidden files
let NERDTreeShowHidden=1
" Show buffer list
let g:airline#extensions#tabline#enabled=1
"}}}

" System ---------------------------------------------------------------------------------------{{{
" Set encoding to UTF-8
set encoding=UTF-8
" Disable bell sound
set noerrorbells
" Disable temp files
set noswapfile
set nobackup
" Define undo directory
set undodir=~/.vim/undodir
set undofile
" Enable filetype detection and filetype specific plugins and indentation
filetype plugin indent on
" Disable compatibility with Vi
set nocompatible
" Allow switching between buffers without writing
set hidden
" Integrate system clipboard, cross-platform
set clipboard^=unnamed,unnamedplus
" Mouse support
set mouse=a
" Write contents of file automatically if :make is called
set autowrite
" Show vim autocomplete pop-up (instead of scratch buffer) and don't auto type
set completeopt=longest,menuone,popup
set completepopup=align:menu,border:off
" Maximize GVim on start
if has("gui_running")
  set lines=999 columns=999
  set guifont=SauceCodePro\ Nerd\ Font:h18
endif
" Faster mode updates
set timeoutlen=1000 ttimeoutlen=100
" Devicons and airline race condition fix: https://github.com/ryanoasis/vim-devicons/issues/266
set t_RV=
"}}}

" Spell checks ---------------------------------------------------------------------------------{{{
" Enable spell checking
set spell spelllang=en
" Highlight spelling errors
highlight clear SpellBad
highlight SpellBad cterm=underline
highlight SpellBad gui=undercurl
" Spell check git commits
autocmd FileType gitcommit setlocal spell
" Autocomplete with dictionary words when spell check is on
set complete+=kspell
"}}}

" Search ---------------------------------------------------------------------------------------{{{
" Ignore case until an upper case is typed in search (smartcase only works together with ignorecase)
set ignorecase smartcase
" Show match as characters are entered
set incsearch
" Allow ripgrep to search from the root of the project and use .gitignore for faster searching
if executable('rg')
  let g:rg_derive_root='true'
endif
" Search in a pop-up
let g:fzf_layout={'window':{'width':0.8,'height':0.8}}
" Show git files on top
let $FZF_DEFAULT_OPTS='--reverse'
"}}}

" Editing --------------------------------------------------------------------------------------{{{
" Make backspace work in insert mode
set backspace=indent,eol,start
" When editing a file, always jump to the last known cursor position.
" Don't do it for commit messages, when the position is invalid, or when
" inside an event handler (happens when dropping a file on gvim).
autocmd BufReadPost *
      \ if &ft != 'gitcommit' && line("'\"") > 0 && line("'\"") <= line("$") |
      \   exe "normal g`\"" |
      \ endif
" Automatically remove trailing white spaces on save
autocmd BufWritePre * :%s/\s\+$//e
"}}}

" NERDTree customization -----------------------------------------------------------------------{{{
" Make sure vim does not open files and other buffers on NerdTree window
" If more than one window and previous buffer was NERDTree, go back to it.
autocmd BufEnter * if bufname('#') =~# "^NERD_tree_" && winnr('$') > 1 | b# | endif
let g:plug_window='noautocmd vertical topleft new'
" Close NERDTree after opening a file in it
let g:NERDTreeQuitOnOpen=1
" Close vim if the only window left is NERDTree
autocmd BufEnter
      \ * if (winnr("$") == 1 && exists("b:NERDTree") && b:NERDTree.isTabTree()) | q | endif
"}}}

" vim-better-whitespace ------------------------------------------------------------------------{{{
let g:strip_whitespace_confirm=0
let g:strip_whitelines_at_eof=1
let g:strip_whitespace_on_save=1
"}}}

" vimwiki for TODOs ----------------------------------------------------------------------------{{{
" Set location to `~/projects/todos/`, exclude `README.md`,
" and set syntax  and file extension to `Markdown`
let g:vimwiki_list = [{'path': '~/projects/todos/',
                      \ 'path_html': '~/projects/todos',
                      \ 'syntax': 'markdown', 'ext': 'md',
                      \ 'exclude_files': ['**/README.md']}]
" Restrict vimwiki's operation to only those paths listed in g:vimwiki_list
let g:vimwiki_global_ext = 0
" Turn off support for other extensions
let g:vimwiki_ext2syntax = {}
" TODOs - open a QuickFix window with incomplete tasks that are in a hyphenated (-) list.
" Open means [ ], or a parent vimwiki marks partly done ([.], [o], [O]) when some subtasks are done.
function! VimwikiFindIncompleteTasks()
  execute 'lvimgrep /- \[[ .oO]\]/ ' . fnameescape(expand('%:p'))
  lopen
endfunction
function! VimwikiFindAllIncompleteTasks()
  VimwikiSearch /- \[[ .oO]\]/
  lopen
endfunction
" TODOs - helpers for the functions below. A list item owns the lines after it that are indented
" deeper than it (its wrapped continuation lines and its subtasks), up to a blank line or a line that
" is indented as deep or less. Lines are given as a list, indexes are 0-based.
function! s:TodoIndent(line) abort
  return len(matchstr(a:line, '^\s*'))
endfunction
function! s:TodoIsItem(line) abort
  return a:line =~# '^\s*\([-*+]\|\d\+[.)]\)\s'
endfunction
" Index of the last line the item at a:i owns (continuation lines and subtasks)
function! s:TodoBlockEnd(lines, i) abort
  let l:indent = s:TodoIndent(a:lines[a:i])
  let l:end = a:i
  while l:end + 1 < len(a:lines) && a:lines[l:end + 1] =~# '\S'
        \ && s:TodoIndent(a:lines[l:end + 1]) > l:indent
    let l:end += 1
  endwhile
  return l:end
endfunction
" Index of the last wrapped continuation line of the item at a:i (stops before its first subtask)
function! s:TodoHeadEnd(lines, i) abort
  let l:indent = s:TodoIndent(a:lines[a:i])
  let l:end = a:i
  while l:end + 1 < len(a:lines) && a:lines[l:end + 1] =~# '\S'
        \ && s:TodoIndent(a:lines[l:end + 1]) > l:indent && !s:TodoIsItem(a:lines[l:end + 1])
    let l:end += 1
  endwhile
  return l:end
endfunction
" TODOs - sort completed top-level tasks to the bottom of the list, each with its continuation
" lines and subtasks
function! VimwikiSortCompletedTasks()
  let l:lines = getline(1, '$')
  let l:rest = []
  let l:done = []
  let l:i = 0
  while l:i < len(l:lines)
    if l:lines[l:i] =~# '^- \[[Xx]\]'
      let l:end = s:TodoBlockEnd(l:lines, l:i)
      call extend(l:done, l:lines[l:i : l:end])
      let l:i = l:end + 1
    else
      call add(l:rest, l:lines[l:i])
      let l:i += 1
    endif
  endwhile
  if empty(l:done)
    return
  endif
  let l:view = winsaveview()
  call setline(1, l:rest + l:done)
  call winrestview(l:view)
endfunction
" TODOs - move completed tasks to an archive file named after the date on line 3 (YYYY-MM-DD-TODO.md),
" next to the current file. A completed task moves with its continuation lines and subtasks. When it
" sits under an item that stays (an open parent task), that parent's line is copied to the archive
" above it for context, and stays in the current file. If the archive exists, the tasks are added
" to its end.
function! VimwikiMoveCompletedTasksToNewFile()
  let l:date = matchstr(getline(3), '\d\{4}-\d\{2}-\d\{2}')
  if empty(l:date)
    echo "Could not find YYYY-MM-DD date on line 3."
    return
  endif
  let l:lines = getline(1, '$')
  let l:keep = []
  let l:moved = []
  " Stack of the list items that enclose the current line: their indent, their lines (the item and
  " its continuation lines) and whether they were copied to the archive already
  let l:parents = []
  let l:i = 0
  while l:i < len(l:lines)
    let l:line = l:lines[l:i]
    if l:line !~# '\S'
      let l:parents = []
    else
      while !empty(l:parents) && l:parents[-1].indent >= s:TodoIndent(l:line)
        call remove(l:parents, -1)
      endwhile
    endif
    if l:line =~# '^\s*- \[[Xx]\]'
      for l:parent in l:parents
        if !l:parent.copied
          call extend(l:moved, l:parent.head)
          let l:parent.copied = 1
        endif
      endfor
      let l:end = s:TodoBlockEnd(l:lines, l:i)
      call extend(l:moved, l:lines[l:i : l:end])
      let l:i = l:end + 1
    elseif s:TodoIsItem(l:line)
      let l:end = s:TodoHeadEnd(l:lines, l:i)
      call add(l:parents, {'indent': s:TodoIndent(l:line), 'head': l:lines[l:i : l:end], 'copied': 0})
      call extend(l:keep, l:lines[l:i : l:end])
      let l:i = l:end + 1
    else
      call add(l:keep, l:line)
      let l:i += 1
    endif
  endwhile
  if empty(l:moved)
    echo "No completed tasks found."
    return
  endif
  let l:archive = expand('%:p:h') . '/' . l:date . '-TODO.md'
  let l:archive_buf = -1
  for l:buf in getbufinfo({'bufloaded': 1})
    if l:buf.name ==# l:archive
      if l:buf.changed
        echo l:archive . " is open with unsaved changes: save or close it first."
        return
      endif
      let l:archive_buf = l:buf.bufnr
    endif
  endfor
  " Write the archive first, so a failed write leaves the current file untouched
  if filereadable(l:archive)
    let l:status = writefile(l:moved, l:archive, 'a')
  else
    let l:status = writefile([getline(1), '', getline(3), ''] + l:moved, l:archive)
  endif
  if l:status != 0
    echo "Could not write " . l:archive
    return
  endif
  if l:archive_buf != -1
    execute 'checktime ' . l:archive_buf
  endif
  let l:view = winsaveview()
  call setline(1, l:keep)
  if line('$') > len(l:keep)
    silent execute (len(l:keep) + 1) . ',$delete _'
  endif
  call winrestview(l:view)
  write
  echo printf("Moved %d lines to %s", len(l:moved), fnamemodify(l:archive, ':t'))
endfunction
"}}}

" Markdown plugins -----------------------------------------------------------------------------{{{
" vim-markdown - disable folding
let g:vim_markdown_folding_disabled=1
" markdown-preview - refresh slower for less CPU load
let g:mkdp_refresh_slow=1
" markdown-preview - custom CSS for github preview
let g:mkdp_markdown_css='~/.dotfiles/.local/github-markdown-css/gh-md.css'
"}}}

" Go plugins -----------------------------------------------------------------------------------{{{
" Run goimports along gofmt on each save
let g:go_fmt_command="goimports"
" Automatically get signature/type info for object under cursor in vim status line
let g:go_auto_type_info=1
" Automatically open auto-complete pop-up when . is typed
au filetype go inoremap <buffer> . .<C-x><C-o>
" Syntax highlighting
let g:go_highlight_fields=1
let g:go_highlight_functions=1
let g:go_highlight_function_calls=1
let g:go_highlight_extra_types=1
let g:go_highlight_operators=1
" Highlight variable in all lines when hovering on it
let g:go_auto_sameids=1
"}}}
