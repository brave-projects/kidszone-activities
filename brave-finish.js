/**
 * Saves a finished KidsZone activity. Every activity page loads this file:
 *
 *   <script src="../../brave-finish.js"></script>
 *
 * Then, when the student enters their code and clicks "I'm done":
 *
 *   braveFinish( {
 *     activity: 'secret-message',   // the name of the activity's folder
 *     code: codeField.value,        // the student code from the teacher, such as LIN-7K42
 *     challenge: 'solved',          // 'solved', 'not-solved', or leave out
 *     quiz: 'correct'               // 'correct', 'incorrect', or leave out
 *   } ).then( function ( result ) {
 *     messageBox.textContent = result.message;
 *     doneButton.disabled = result.saved;
 *   } );
 *
 * It always answers with { saved: true or false, message: text for the
 * student }. Send only these four things: never a name, age or email.
 */
( function () {
	'use strict';

	var site = 'https://braveprojects.org'; // tools/build.py --site changes this for testing.
	var review = location.pathname.indexOf( '/review/' ) !== -1;

	window.braveSite = site;

	window.braveFinish = function ( finish ) {
		// Copies waiting for approval are not on KidsZone yet, so they save nothing.
		if ( review ) {
			return Promise.resolve( { saved: true, message: 'Review copy: nothing was saved. On KidsZone, this finish would be recorded.' } );
		}

		// Sent as a plain form, so browsers need no extra permission request first.
		var form = new URLSearchParams();
		[ 'activity', 'code', 'challenge', 'quiz' ].forEach( function ( name ) {
			form.set( name, finish[ name ] || '' );
		} );

		return fetch( site + '/wp-json/brave/v1/kids-completions', { method: 'POST', body: form, credentials: 'omit' } ).then( function ( response ) {
			return response.json();
		} ).then( function ( answer ) {
			return { saved: answer.saved === true, message: String( answer.message ) };
		} ).catch( function () {
			return { saved: false, message: 'We could not save this. Check your internet and try again.' };
		} );
	};
}() );
